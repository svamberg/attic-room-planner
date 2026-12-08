# Attic Room Planner

A small browser tool for planning furniture in rooms with **sloped ceilings** – attics,
lofts and mansards. It shows a 2D floor plan and a 3D view side by side, checks collisions
with the slope, roof beams, doors and windows, and keeps the whole design in one plain JSON
file. That makes it easy to edit **by hand or together with an AI assistant**: the AI changes
the JSON, and the page reloads it automatically.

**Live demo:** <https://svamberg.github.io/attic-room-planner/planner.html> – runs right in
the browser; changes can only be downloaded as JSON there. To save straight to disk, run
`./serve.py` locally (see [Quick start](#quick-start)).

The user interface is in English and Czech (switch in the top-right corner); other
languages can be added as a single file.

![Floor plan and 3D view](docs/screenshot.png)

## Features

- **Sloped ceiling**: knee wall height plus slope run or angle; contour lines with ceiling
  height in the floor plan.
- **Roof structure as obstacles**: posts, horizontal beams, and sloped beams and braces
  defined by two 3D points.
- **Openings**: doors (hinge side, swing direction, door in a niche), wall windows and
  roof windows in the slope. A roof window can sit in a **recess** with its own linings; the
  ceiling is higher inside the recess, so e.g. a monitor on the desk can stand right under
  the window.
- **Fixtures**: sockets, switches and ceiling lights. The planner warns when furniture
  covers a socket.
- **Furniture library**: beds, trundle and captain's beds, loft beds, wardrobes, desks,
  monitors, shelves, chests of drawers, steps, rugs.
- **Custom built-ins**:
  - wardrobes that follow the slope (`slopeFit`);
  - double-door sections with drawers;
  - sliding doors;
  - corner wardrobes with a 45° front.
  - On slope-fit wardrobes, a door leaf hinged on the low side gets a straight top edge with
    a small triangular door above it, so every door can actually open.
- **Checks**:
  - furniture hitting the slope, other furniture or obstacles;
  - blocked doors and covered windows;
  - free space in front of furniture;
  - ceiling height in front of wardrobe doors;
  - headroom above the mattress.
- **Area stats**: floor area, area with height ≥ 190 cm, area under furniture, free floor.
- **Editing**: drag with snapping, keyboard moves and rotation, undo/redo, variants as
  separate JSON files.
- **Views**: overview, toward the slope, eye level from the door, top view. PNG export.
  Camera and view can be set in the URL.
- **Export for a joiner**: `export.py` writes the empty room (walls, slope, roof structure,
  window recess, door, sockets) as DXF in 2D and 3D plus a dimensioned PDF drawing.

![3D details: slope-fit wardrobe with a triangular top door, corner wardrobe variant](docs/3d-details.png)

![Recessed roof window with a 24" monitor standing in the recess](docs/window-recess.png)

## Quick start

Requirements: Python 3 and a current browser. There is no build step and no
dependencies to install; three.js is bundled in `vendor/`.

```sh
git clone https://github.com/svamberg/attic-room-planner.git
cd attic-room-planner
./serve.py            # or: python3 serve.py [port]
```

Open <http://127.0.0.1:8765/planner.html>. The example `room.json` loads by default; other
variants are in the file selector.

`serve.py` serves the files and lets the page **save** JSON back to disk. Every save keeps
the previous version in `history/`. Without the server (any static web server, GitHub Pages)
the planner still works read-only, and *Save* downloads the JSON instead.

### URL parameters

| Parameter | Example | Meaning |
|---|---|---|
| `f` | `?f=room-corner-wardrobe.json` | file to open |
| `lang` | `&lang=cs` | UI language (remembered in the browser) |
| `view` | `&view=door` | initial view: `iso`, `slope`, `door`, `top` |
| `cam` | `&cam=110,330,160,349,170,135` | camera `x,y,z` and target `x,y,z` in room cm |
| `labels` | `&labels=0` | hide 3D labels (useful for screenshots) |

## Export for a joiner (DXF, PDF)

When someone else designs the built-ins, e.g. a joiner or a kitchen studio, they need the
room itself, not your furniture. `export.py` reads a room JSON and exports everything except
the furniture:

```sh
./export.py room.json            # → export/room-3d.dxf, room-plan.dxf, room-drawing.svg/.pdf
./export.py room.json -o out -n attic
```

| File | Contents |
|---|---|
| `*-plan.dxf` | 2D floor plan in **mm**. It shows the outline and niches, the slope break and ceiling height contours every 20 cm, the roof structure, window, door swing, radiator, and sockets with their height. |
| `*-3d.dxf` | 3D model in **mm** made of 3D faces, with one layer per part: `FLOOR`, `WALLS`, `SLOPE`, `CEILING`, `NICHE`, `WINDOW`, `WINDOW_LINING`, `DOOR`, `ROOF_STRUCTURE`, `RADIATOR`, `SOCKETS`, `LIGHT`. |
| `*-drawing.pdf` / `.svg` | Dimensioned drawing in **cm** for people without CAD. It has the floor plan, a cross-section through the slope, and a section through the window recess. |

DXF (version R12, ASCII) is the usual exchange format for joinery and CAD software
(AutoCAD, BricsCAD, SketchUp Pro, Fusion, LibreCAD, …). Send it together with the PDF.
The script needs only Python 3. Converting the drawing to PDF uses Inkscape or `rsvg-convert`
if one is installed; otherwise print the SVG from a browser.

## Working with an AI assistant

The planner was built for designing a room in conversation with an AI coding assistant
(e.g. Claude Code). Here is how that works:

1. Run `./serve.py` and keep the page open.
2. Ask the assistant to edit the JSON, e.g. *"move the bed along the partition and hide it
   from the door with a 120 cm wardrobe"*.
3. The page checks the file every 2 seconds and reloads it when it changes. If you have
   unsaved changes of your own, it asks first.
4. Drag things around yourself and press *Save*. The assistant then sees your changes in
   the file.

Tips:

- Keep one JSON file per variant (*Save as variant…*) so they can be compared.
- `meta.description` and per-item `note` fields are a good place for reasoning and
  measurements that the assistant should keep in mind.
- The assistant can verify a design without a browser window: run headless Chromium with
  `--dump-dom` and read the `#problems` and `#stats` elements. Use `--screenshot` together
  with the `cam` and `labels=0` URL parameters to get images.

## Model (JSON)

All lengths are in centimetres. The coordinate system:

- `x` runs along the room length from wall **W** (`x = 0`) to wall **E**.
- `y` runs from wall **S** (`y = 0`), where the slope starts, to wall **N**.
- `z` is the height above the floor.
- `rot` is the direction the front of an item faces: `0` → +y, `90` → −x, `180` → −y,
  `270` → +x. For `90` and `270` the footprint is `d` along x and `w` along y.

```jsonc
{
  "meta": { "name": "My attic room", "description": "…" },
  "room": {
    "length": 349, "depth": 540, "height": 256,          // x, y, flat ceiling height
    "wallThickness": 15,                                  // drawing only
    "slope": { "kneeHeight": 70, "run": 255 },           // or "angle": 36 instead of run
    "niches": [{ "wall": "W", "offset": 420, "length": 120, "depth": 18 }],
    "wallNames": { "S": "gable wall", "N": "partition", "W": "inner wall", "E": "outer wall" }
  },
  "openings": [
    { "id": "door", "name": "Door", "type": "door", "wall": "W", "offset": 450, "width": 90,
      "height": 197, "hinge": "right", "swing": "in", "inset": 18 },
    { "id": "win", "name": "Roof window", "type": "roofWindow", "offset": 134, "width": 72,
      "zBottom": 115, "zTop": 234,
      "section": [[61.7, 115], [61.7, 164.5], [157, 234], [224.8, 234]] }   // optional recess
  ],
  "obstacles": [
    { "id": "post", "name": "Roof post", "type": "post", "x": 218, "y": 276, "w": 15, "d": 15, "h": 256 },
    { "id": "brace", "name": "Sloped brace", "type": "strut",
      "x": 225.5, "y": 21, "z": 0, "x2": 225.5, "y2": 265, "z2": 256, "w": 15, "d": 15 }
  ],
  "fixtures": [
    { "id": "s1", "type": "socket", "name": "Socket", "wall": "E", "offset": 419, "z": 25 },
    { "id": "l1", "type": "light", "name": "Ceiling light", "x": 175, "y": 390 }
  ],
  "furniture": [
    { "id": "wr", "name": "Slope wardrobe", "type": "wardrobe", "x": 299, "y": 150,
      "w": 185, "d": 50, "h": 245, "rot": 90, "clear": 60,
      "slopeFit": true, "sections": 2, "drawers": 3, "drawerH": 22 }
  ]
}
```

### Item fields

| Field | Applies to | Meaning |
|---|---|---|
| `x`, `y`, `z` | all | position of the footprint corner with the lowest x and y; height above the floor |
| `w`, `d`, `h` | all | width, depth, height (before rotation) |
| `rot` | all | 0 / 90 / 180 / 270, see above |
| `clear` | all | free space needed in front of the item (dashed rectangle) |
| `collide: false` | all | ignore in collision checks (rugs are ignored automatically) |
| `group` | all | items in the same group do not check the front space against each other (joined built-ins) |
| `color`, `note` | all | display colour, free-text note |
| `mh` | `bed`, `cabinbed` | mattress top height |
| `trundle`, `drawers` | `cabinbed` | pull-out trundle, number of drawers |
| `dh` | `loftbed` | height of the bed base |
| `cols`, `rows`, `back` | `shelf` | grid and back panel |
| `sections` | `wardrobe` | number of double-door sections (default ≈ one per 90 cm) |
| `drawers`, `drawerH` | `wardrobe`, `cornerwardrobe` | drawers at the bottom |
| `slide`, `panels` | `wardrobe` | sliding doors and number of panels |
| `slopeFit` | `wardrobe` | top follows the slope (2 cm gap); `slopeGap` overrides the gap |
| `corner`, `dA`, `dB` | `cornerwardrobe` | corner (`NE`, `NW`, `SE`, `SW`) and arm depths at walls S/N and W/E |
| `section` | `roofWindow` | recess cut as four `[y, z]` points: bottom edge of the opening in the slope, bottom edge of the frame, top edge of the frame, top edge of the opening in the slope. Vertical bottom lining = same `y` for the first two points; horizontal top lining = same `z` for the last two |
| `x2`, `y2`, `z2` | `strut` | end point of a sloped beam (cross-section `w` × `d`) |

**Furniture types:** `bed`, `cabinbed`, `loftbed`, `stairs`, `wardrobe`, `cornerwardrobe`,
`desk`, `chair`, `monitor`, `shelf`, `drawers`, `wallshelf`, `rug`, `box`.

**Obstacle types:** `beam`, `strut`, `post`, `radiator`, `box`.

**Opening types:** `door`, `window` (in a wall, with `zBottom` / `zTop`), `roofWindow` (in
the slope).

The examples in this repository describe a real attic room (349 × 540 cm, knee wall 70 cm)
in three variants:

- `room.json`: bed along the partition, hidden behind a divider wardrobe
- `room-sliding-doors.json`: built-in wardrobe with sliding doors
- `room-corner-wardrobe.json`: corner wardrobe with a 45° front

## Adding a language

1. Copy `lang/cs.js` to `lang/<code>.js` and translate the values. The keys are the English
   strings, and `{placeholders}` must stay as they are.
2. Import it in `planner.html` and add it to `LANGS`.

## Keyboard

| Key | Action |
|---|---|
| drag | move (snaps to walls and edges; `Shift` = 1 cm steps, `Alt` = no snapping) |
| `R` / `Shift+R` | rotate by 90° |
| arrows / `Shift`+arrows | move by 1 / 10 cm |
| `Del` | delete |
| `Ctrl+D` | duplicate |
| `Ctrl+Z` / `Ctrl+Y` | undo / redo |
| `Ctrl+S` | save |

## License

MIT, see [LICENSE](LICENSE). Bundled [three.js](https://threejs.org/) r160 is also MIT
licensed, see [vendor/LICENSE-three.js](vendor/LICENSE-three.js).
