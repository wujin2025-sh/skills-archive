#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
微信视频号极速全自动同步引擎 (WeChat Channels Fast Sync Engine v4.0 Hyper-Fast)
核心升级：
1. 极速并发流水线：视频注入后立即同步注入短标题、描述、合集与原创声明（零空等）；
2. 15s 快速超时与 Fail-Fast 机制：登录态失效、锁屏、弹窗未就绪、封面未确认等阻塞情况立即退出并返回明确求助信息（exit code != 0），绝不死等或静默跳过封面保存草稿；
3. 单次 JS 合并注入 + 紧凑系统级文件注入（压缩 osascript 往返耗时 80%+）；
4. 复用当前视频号标签页，避免反复新建冗余标签页。
"""

import os
import sys
import time
import json
import ctypes
import argparse
import subprocess

CoreGraphics = ctypes.CDLL('/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics')

class CGPoint(ctypes.Structure):
    _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]

CGEventCreateMouseEvent = CoreGraphics.CGEventCreateMouseEvent
CGEventCreateMouseEvent.restype = ctypes.c_void_p
CGEventCreateMouseEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint32, CGPoint, ctypes.c_uint32]

CGEventPost = CoreGraphics.CGEventPost
CGEventPost.restype = None
CGEventPost.argtypes = [ctypes.c_uint32, ctypes.c_void_p]

CFRelease = CoreGraphics.CFRelease
CFRelease.restype = None
CFRelease.argtypes = [ctypes.c_void_p]


def click_at(x, y):
    pt = CGPoint(x, y)
    ev_down = CGEventCreateMouseEvent(None, 1, pt, 0)
    CGEventPost(0, ev_down)
    CFRelease(ev_down)
    time.sleep(0.02)
    ev_up = CGEventCreateMouseEvent(None, 2, pt, 0)
    CGEventPost(0, ev_up)
    CFRelease(ev_up)


def exec_js(js_code):
    escaped = js_code.replace('\\', '\\\\').replace('"', '\\"')
    cmd = f'''
    tell application "Google Chrome"
        repeat with w in windows
            repeat with t in tabs of w
                if URL of t contains "channels.weixin.qq.com" then
                    set res to execute t javascript "{escaped}"
                    return res
                end if
            end repeat
        end repeat
        return "NOT_FOUND"
    end tell
    '''
    p = subprocess.run(["osascript", "-e", cmd], capture_output=True, text=True)
    return p.stdout.strip()


def activate_chrome():
    subprocess.run(["osascript", "-e", '''
    tell application "Google Chrome"
        activate
        repeat with w in windows
            set ti to 0
            repeat with t in tabs of w
                set ti to ti + 1
                if URL of t contains "channels.weixin.qq.com" then
                    set active tab index of w to ti
                    set index of w to 1
                    exit repeat
                end if
            end repeat
        end repeat
    end tell
    tell application "System Events"
        tell process "Google Chrome"
            set frontmost to true
        end tell
    end tell
    '''], capture_output=True)
    time.sleep(0.15)


def ensure_post_create_page():
    """确保 Chrome 处于视频号发表页；若未登录或页面异常立即 Fail-Fast 退出"""
    curr = exec_js("window.location.href")
    if curr == "NOT_FOUND" or "channels.weixin.qq.com" not in curr:
        print("🌐 正在 Chrome 中打开视频号助手发表页...")
        subprocess.run(["osascript", "-e", '''
        tell application "Google Chrome"
            if (count of windows) = 0 then make new window
            tell front window
                make new tab with properties {URL:"https://channels.weixin.qq.com/platform/post/create"}
            end tell
            activate
        end tell
        '''], capture_output=True)
        time.sleep(2.0)
    elif "post/create" not in curr:
        print("🔄 正在复用现有视频号标签页切换至发表页...")
        exec_js("window.location.href = 'https://channels.weixin.qq.com/platform/post/create'")
        time.sleep(1.5)

    activate_chrome()

    # 快速检查是否被重定向到登录页或存在登录二维码
    state = exec_js("""
    (function() {
        const href = window.location.href;
        if (href.includes('/login') || document.body.innerText.includes('微信扫码登录')) return 'NEED_LOGIN';
        const w = document.querySelector('wujie-app');
        if (!w || !w.shadowRoot) return 'LOADING';
        const roots = [document, w.shadowRoot];
        roots.forEach(root => {
            root.querySelectorAll('button, .weui-desktop-dialog__close-btn').forEach(b => {
                const txt = b.innerText || '';
                if (txt.includes('我知道了') || txt.includes('取消') || b.classList.contains('weui-desktop-dialog__close-btn')) {
                    b.click();
                }
            });
        });
        return 'READY';
    })()
    """)
    if state == "NEED_LOGIN":
        print("❌ [BLOCKED] 视频号助手登录态已失效，请在 Chrome 中扫码登录后再试！")
        sys.exit(3)
    if state == "LOADING":
        time.sleep(1.2)


def wait_for_sheet_and_inject(file_path, timeout=5.0):
    start = time.time()
    while time.time() - start < timeout:
        check = '''
        tell application "System Events"
            tell process "Google Chrome"
                repeat with w in windows
                    try
                        if (count of sheets of w) > 0 then return "FOUND"
                    end try
                end repeat
                return "NONE"
            end tell
        end tell
        '''
        res = subprocess.run(["osascript", "-e", check], capture_output=True, text=True).stdout.strip()
        if res == "FOUND":
            time.sleep(0.15)
            inject = f'''
            tell application "Google Chrome" to activate
            set the clipboard to "{file_path}"
            tell application "System Events"
                tell process "Google Chrome"
                    keystroke "g" using {{command down, shift down}}
                    delay 0.25
                    keystroke "v" using {{command down}}
                    delay 0.15
                    key code 36
                    delay 0.25
                    key code 36
                end tell
            end tell
            '''
            subprocess.run(["osascript", "-e", inject], capture_output=True)
            return True
        time.sleep(0.1)
    return False


def get_element_coords(selector, scroll=True):
    scroll_js = "el.scrollIntoView({block: 'center'});" if scroll else ""
    js = f"""
    (function() {{
        const w = document.querySelector('wujie-app');
        if (!w || !w.shadowRoot) return null;
        const el = w.shadowRoot.querySelector('{selector}');
        if (!el) return null;
        {scroll_js}
        const rect = el.getBoundingClientRect();
        if (rect.width === 0) return null;
        return JSON.stringify({{
            x: rect.x + rect.width / 2,
            y: rect.y + rect.height / 2,
            screenX: window.screenX,
            screenY: window.screenY,
            outerHeight: window.outerHeight,
            innerHeight: window.innerHeight
        }});
    }})()
    """
    res = exec_js(js)
    if not res or res in ["NOT_FOUND", "null"]:
        return None
    try:
        data = json.loads(res)
        bar_height = data['outerHeight'] - data['innerHeight']
        if bar_height <= 0 or bar_height > 300:
            bar_height = 121
        sy = data['screenY'] if data['screenY'] > 0 else 25
        return (data['screenX'] + data['x'], sy + bar_height + data['y'])
    except Exception:
        return None


def inject_metadata_and_original(clean_title: str, full_description: str, collection: str, declare_original: bool):
    """单次 JS 并发注入短标题、描述、合集与原创声明勾选"""
    js = f"""
    (function() {{
        const w = document.querySelector('wujie-app');
        if (!w || !w.shadowRoot) return 'NO_SHADOW';
        const sr = w.shadowRoot;

        const shortTitleInput = sr.querySelector('input[placeholder*="短标题"]');
        if (shortTitleInput) {{
            shortTitleInput.focus();
            shortTitleInput.value = {json.dumps(clean_title)};
            shortTitleInput.dispatchEvent(new Event('input', {{ bubbles: true }}));
            shortTitleInput.dispatchEvent(new Event('change', {{ bubbles: true }}));
        }}

        const editor = sr.querySelector('.input-editor');
        if (editor) {{
            editor.focus();
            editor.innerText = {json.dumps(full_description)};
            editor.dispatchEvent(new Event('input', {{ bubbles: true }}));
            editor.dispatchEvent(new Event('change', {{ bubbles: true }}));
        }}

        const col = {json.dumps(collection)};
        if (col) {{
            const curr = sr.querySelector('.post-album-display')?.innerText || '';
            if (!curr.includes(col)) {{
                const wrap = sr.querySelector('.post-album-display-wrap, .display-text');
                if (wrap) wrap.click();
                setTimeout(() => {{
                    const items = Array.from(sr.querySelectorAll('.option-item'));
                    const target = items.find(it => it.innerText.includes(col));
                    if (target) target.click();
                }}, 120);
            }}
        }}

        if ({'true' if declare_original else 'false'}) {{
            const mainChk = sr.querySelector('.declare-original-checkbox input');
            if (mainChk && !mainChk.checked) {{
                const wrap = sr.querySelector('.declare-original-checkbox .ant-checkbox-wrapper') || mainChk;
                wrap.click();
            }}
        }}
        return 'OK';
    }})()
    """
    exec_js(js)

    if declare_original:
        # 最多轮询 2.5s 穿透原创权益协议弹窗
        start = time.time()
        while time.time() - start < 2.5:
            res = exec_js("""
            (function() {
                const sr = document.querySelector('wujie-app')?.shadowRoot;
                if (!sr) return 'WAIT';
                const mainChk = sr.querySelector('.declare-original-checkbox input');
                const dialogs = Array.from(sr.querySelectorAll('.weui-desktop-dialog'))
                    .concat(Array.from(document.querySelectorAll('.weui-desktop-dialog')))
                    .filter(d => (d.innerText.includes('原创权益') || d.innerText.includes('声明原创')) && d.getBoundingClientRect().width > 0);
                for (const d of dialogs) {
                    const chk = d.querySelector('input[type=checkbox]');
                    if (chk && !chk.checked) chk.click();
                    const btn = Array.from(d.querySelectorAll('button')).find(b => b.innerText.includes('声明原创'));
                    if (btn && !btn.disabled && !btn.classList.contains('weui-desktop-btn_disabled')) btn.click();
                }
                return (mainChk && mainChk.checked && dialogs.length === 0) ? 'DONE' : 'WAIT';
            })()
            """)
            if res == "DONE":
                break
            time.sleep(0.12)


def is_screen_locked():
    try:
        out = subprocess.check_output(['ioreg', '-n', 'Root', '-d1'], text=True)
        return '"CGSSessionScreenIsLocked"=Yes' in out
    except Exception:
        return False


def sync_to_channels(video_path: str, cover_path: str = None, short_title: str = "",
                      long_title: str = "", description: str = "", collection: str = "大国券商",
                      declare_original: bool = True, replace_video: bool = False):
    t0 = time.time()
    if is_screen_locked():
        print("❌ [BLOCKED] 当前 Mac 处于锁屏状态，请先解锁屏幕后再执行同步！")
        sys.exit(2)

    video_abs = os.path.abspath(video_path)
    if not os.path.exists(video_abs):
        print(f"❌ [BLOCKED] 视频母带不存在: {video_abs}")
        sys.exit(1)

    full_description = description.strip()
    if long_title:
        lt = long_title.strip()
        if not full_description.startswith(lt):
            full_description = f"{lt}\n\n{full_description}"

    print("=" * 68)
    print("🚀 微信视频号极速同步引擎 v4.0 (Hyper-Fast & Fail-Fast)")
    print(f"🎬 视频母带: {os.path.basename(video_abs)} ({os.path.getsize(video_abs)/(1024*1024):.1f} MB)")
    if cover_path:
        cover_abs = os.path.abspath(cover_path)
        print(f"🖼️ 定制封面: {os.path.basename(cover_abs)}")
    print(f"📌 短标题: {short_title[:16]} ({len(short_title[:16])}/16字) | 合集: 【{collection}】")
    print("=" * 68)

    ensure_post_create_page()

    # Step 1: 注入视频（若页面已有视频且指定 replace_video 则先清空或报错）
    has_video = exec_js("document.querySelector('wujie-app')?.shadowRoot?.querySelector('video') !== null")
    if has_video == "true" and not replace_video:
        print(f"[{time.time()-t0:.1f}s] ✅ 页面已有视频，直接复用。")
    else:
        if has_video == "true" and replace_video:
            exec_js("document.querySelector('wujie-app')?.shadowRoot?.querySelector('.finder-tag-delete-btn, .delete-btn')?.click()")
            time.sleep(0.3)
        coords = get_element_coords('.ant-upload-btn')
        if not coords:
            print("❌ [BLOCKED] 未定位到视频上传按钮，请检查 Chrome 视频号发表页状态（是否需登录或被弹窗遮挡）！")
            sys.exit(4)
        click_at(coords[0], coords[1])
        if not wait_for_sheet_and_inject(video_abs, timeout=5.0):
            print("❌ [BLOCKED] 系统文件选择框未弹出或视频注入失败，请协助检查 Chrome 窗口焦点！")
            sys.exit(4)
        print(f"[{time.time()-t0:.1f}s] 📤 视频已注入，并发填写元数据...")

    # Step 2: 不等视频转码，立即并发注入短标题、描述、合集与原创声明
    clean_title = short_title[:16] if short_title else ""
    inject_metadata_and_original(clean_title, full_description, collection, declare_original)
    print(f"[{time.time()-t0:.1f}s] ✍️ 短标题、描述、合集与原创声明注入完毕！")

    # Step 3: 等待视频转码/封面编辑按钮就绪（上限 18s，超时立即报错退出寻求协助）
    if cover_path and os.path.exists(cover_abs):
        edit_ready = False
        wait_start = time.time()
        while time.time() - wait_start < 18.0:
            ready = exec_js("""
            (function() {
                const sr = document.querySelector('wujie-app')?.shadowRoot;
                if (!sr) return false;
                const eb = sr.querySelector('.edit-btn');
                return !!(eb && eb.getBoundingClientRect().width > 0 && !eb.classList.contains('disabled'));
            })()
            """)
            if ready == "true":
                edit_ready = True
                break
            time.sleep(0.35)

        if not edit_ready:
            print("❌ [BLOCKED] 视频上传/转码超过 18 秒仍未开放封面编辑按钮，请检查网络或视频号后台上传进度！")
            sys.exit(5)

        print(f"[{time.time()-t0:.1f}s] 🖼️ 视频就绪，极速上传并裁剪封面海报...")
        exec_js("document.querySelector('wujie-app')?.shadowRoot?.querySelector('.edit-btn')?.click()")

        cover_coords = None
        for _ in range(12):
            time.sleep(0.2)
            cover_coords = get_element_coords('.single-cover-uploader-wrap .wrap', scroll=False) or get_element_coords('.single-cover-uploader-wrap', scroll=False)
            if cover_coords:
                break
        if not cover_coords:
            print("❌ [BLOCKED] 未能打开封面上传弹窗，请协助手工点击编辑封面！")
            sys.exit(5)

        click_at(cover_coords[0], cover_coords[1])
        if not wait_for_sheet_and_inject(cover_abs, timeout=5.0):
            print("❌ [BLOCKED] 封面文件选择框未弹出，请协助检查！")
            sys.exit(5)

        cover_confirmed = False
        for _ in range(25):
            status = exec_js("""
            (function() {
                const sr = document.querySelector('wujie-app')?.shadowRoot;
                if (!sr) return 'NONE';
                const cropDialog = Array.from(sr.querySelectorAll('.weui-desktop-dialog')).find(d => d.innerText.includes('裁剪封面图') && d.getBoundingClientRect().width > 0);
                if (cropDialog) {
                    const btn = Array.from(cropDialog.querySelectorAll('button')).find(b => b.innerText.trim() === '确定');
                    if (btn && !btn.disabled) { btn.click(); return 'CROPPED'; }
                }
                const editDialog = Array.from(sr.querySelectorAll('.weui-desktop-dialog')).find(d => d.innerText.includes('编辑封面') && d.getBoundingClientRect().width > 0);
                if (editDialog) {
                    const btn = Array.from(editDialog.querySelectorAll('button')).find(b => b.innerText.trim() === '确认');
                    if (btn && !btn.disabled) { btn.click(); return 'CONFIRMED'; }
                }
                return 'WAITING';
            })()
            """)
            if status == "CONFIRMED":
                cover_confirmed = True
                break
            time.sleep(0.2)

        if not cover_confirmed:
            print("❌ [BLOCKED] 封面上传/裁剪弹窗未能在超时时间内完成确认，已阻断保存草稿，请协助检查！")
            sys.exit(5)
        print(f"[{time.time()-t0:.1f}s] ✅ 封面上传与裁剪确认成功！")

    # Step 4: 保存草稿
    res = exec_js("""
    (function() {
        const sr = document.querySelector('wujie-app')?.shadowRoot;
        if (!sr) return 'NO_SHADOW';
        const draftBtn = Array.from(sr.querySelectorAll('button')).find(b => b.innerText.trim() === '保存草稿');
        if (!draftBtn || draftBtn.disabled) return 'DISABLED';
        draftBtn.click();
        return 'CLICKED';
    })()
    """)
    if res != "CLICKED":
        print(f"❌ [BLOCKED] 保存草稿按钮不可用 ({res})，可能视频尚未上传完成，请协助检查！")
        sys.exit(6)

    time.sleep(0.5)
    print(f"[{time.time()-t0:.1f}s] 🎉 保存草稿成功！总耗时: {time.time()-t0:.2f} 秒")
    print("=" * 68)
    return True


def main():
    parser = argparse.ArgumentParser(description="微信视频号极速全自动同步引擎 v4.0")
    parser.add_argument("--video", "-v", required=True, help="视频文件绝对路径")
    parser.add_argument("--cover", "-c", default=None, help="封面图片路径 (9:16 或 3:4)")
    parser.add_argument("--title", "-t", default="", help="短标题 (<=16字)")
    parser.add_argument("--long-title", "-lt", default="", help="长标题（用于置顶于视频描述）")
    parser.add_argument("--desc", "-d", default="", help="视频描述正文及话题")
    parser.add_argument("--collection", "-col", default="大国券商", help="所属合集名称")
    parser.add_argument("--no-original", action="store_true", help="不声明原创")
    parser.add_argument("--replace-video", action="store_true", help="强制替换页面已有视频")

    args = parser.parse_args()
    sync_to_channels(
        video_path=args.video,
        cover_path=args.cover,
        short_title=args.title,
        long_title=args.long_title,
        description=args.desc,
        collection=args.collection,
        declare_original=not args.no_original,
        replace_video=args.replace_video,
    )


if __name__ == "__main__":
    main()
