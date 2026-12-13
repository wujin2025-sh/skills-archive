# Flowchart Syntax

## Basic Structure

```mermaid
flowchart TD
  A[Client] --> B[API Gateway]
  B --> C[Auth Service]
  B --> D[Order Service]
  D --> E[(Order DB)]
  C --> F[(User DB)]

  subgraph Services
    C
    D
  end
```

## Direction

| Keyword | Direction |
|---------|-----------|
| `TD` / `TB` | Top to bottom |
| `LR` | Left to right |
| `RL` | Right to left |
| `BT` | Bottom to top |

## Node Shapes

| Syntax | Shape | Use for |
|--------|-------|---------|
| `[text]` | Rectangle | Default nodes |
| `(text)` | Rounded rectangle | Processes |
| `{text}` | Diamond | Decisions |
| `[(text)]` | Cylinder | Databases |
| `[[text]]` | Subroutine | External calls |
| `((text))` | Circle | Start/end points |
| `>text]` | Flag | Async events |
| `{{text}}` | Hexagon | Preparation steps |

## Arrow Types

| Syntax | Style | Use for |
|--------|-------|---------|
| `-->` | Arrow | Normal flow；业务数据流图约定为**联机实时** |
| `---` | Line | Connection (no direction) |
| `-.->` | Dashed arrow | Optional/async；业务数据流图约定为**应急/降级回切** |
| `==>` | Thick arrow | Important flow；业务数据流图约定为**文件/批量交互** |
| `--x` | X end | Termination |
| `--o` | Circle end | Reference |

**线型语义编码**：同一张图用线型区分交互性质（实线=联机 / 点线=应急 / 粗线=文件）并在图下配图例，比用颜色编码系统归属更有效；配色建议 ≤2 色系。

## Labels on Arrows

```mermaid
flowchart LR
  A -->|yes| B
  A -->|no| C
  B -->|"with quotes"| D
```

## Subgraphs

```mermaid
flowchart TD
  subgraph "Frontend Layer"
    A[Web App]
    B[Mobile App]
  end

  subgraph "Backend Layer"
    C[API Server]
    D[Worker]
  end

  A & B --> C
  C --> D
```

## Node Labels & Layout Tuning (Obsidian)

- Node labels can be wrapped with `<br/>` to make nodes taller **without widening the canvas** — the preferred fix when a diagram looks flat after Obsidian scales it to container width: `F["交易参数管理<br/>前台系统"]`.
- In `flowchart LR`, `nodeSpacing` controls vertical gaps between nodes **in the same column**; a single-node-per-column chain is unaffected. To increase apparent height: shrink `rankSpacing`, shorten edge labels, wrap node labels, then (minor) increase `diagramPadding`.
- Init example: `%%{init: {"themeVariables":{"fontSize":"16px"},"flowchart":{"nodeSpacing":120,"rankSpacing":70,"curve":"basis","diagramPadding":40}}}%%`.
- Do not put `<br/>` in **edge** labels — it widens the canvas; move long field/evidence text to a note under the diagram.

## Special Characters

Wrap in quotes for special characters:
```mermaid
flowchart LR
  A["Node: with colon"]
  B["Node (with parens)"]
  A --> B
```
