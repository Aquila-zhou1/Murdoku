# Murdoku Solver

![](./img/Preview.png)

An web app for solving all the [Murdoku puzzles](https://murdoku.com/book), taking natural-language constraints as input and generating the answers automatically. It combines an editable scene, a compositional formal clue language, and optional LLM translation. Python 3.10+ with Google OR-Tools CP-SAT. Install dependencies with `python -m pip install -r requirements.txt`.

## Start

```powershell
python -m pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:8765. Alternatively double-click `start.bat`. Ctrl+C stops the server. `python app.py --port 9000` changes its port.

Click **Load example**, then **Solve case** to check the local solver. Its unique solution is Alice (1,1), Bob (2,3), Carol (3,4), Dan (4,2); Carol is the killer.

## Fixed rules

Exactly one person per row, exactly one person per column, and the victim alone with the killer in one room are always enforced. The map must therefore be square and have as many people as rows, including the victim. These rules cannot be disabled by JSON imports. Older files with rule switches load with all three rules enabled. A single map is supported, with sizes 2×2 through 16×16.

## Map editing

- **Rooms:** enter a Room ID, click **Paint this room**, and paint cells by clicking or dragging. Distinct room IDs form walls; all cells with one ID count as one room, even if disconnected. Keep IDs consistent with clues.
- **Furniture:** use **Select furniture cells**. Click for one cell; drag a rectangle for multiple cells; Ctrl-click (Command-click on Mac) adds/removes separate cells. Right-click inside the selection, choose a type, and all selected cells become one object with one automatically generated ID. Right-clicking an unselected cell selects just that cell. IDs are never entered manually. A button and Shift+F10 also open the type menu.
- **Empty:** uncovered cells default to empty. Assigning `empty` removes furniture from selected cells; it does not create one shared empty object. Removing a subset of an existing object's cells leaves the rest of that object's footprint and ID intact. Changing type creates a new ID, so check existing object-specific clues afterward.
- **Access:** each menu assignment uses its type's default occupiability (chairs/beds allowed; plants/tables/shelves disallowed). Disable **Use type's default access** to override it for the new object, according to the puzzle legend. Custom types default to non-occupiable unless overridden. Blocking a cell is a separate map tool and is preserved when furniture changes.
- **Inventory:** click an item to select its whole footprint. No manual furniture IDs or placement forms remain.

Person metadata provides explicit genders and tags. Gender defaults to unknown; the language refuses `men`/`women` until every person's gender is entered. Tags are user-defined complete groups (e.g. keeper/visitor). Optional room metadata includes a numeric label and tags (e.g. island/habitat). The solver never infers these attributes from a name.

Drafts save automatically in this browser's local storage. Export JSON for a permanent file. Import/export includes original statements, formal clues, metadata, room cells, furniture IDs, access flags, and optional interior walls. Invalid or unfinished formal text can be imported with an otherwise valid map and fixed separately. Creating a new map clears rooms/furniture and keeps people/clues.

## LLM configuration: three settings

A `.env` file is created beside `app.py`. Edit it locally:

```dotenv
LLM_API_KEY=your_api_key
LLM_BASE_URL=https://your-provider.example/v1
LLM_MODEL=your_model_name
```

Use the provider's **OpenAI-compatible Chat Completions API base URL**, not its browser chat website. The adapter appends `/chat/completions` unless already supplied. Arbitrary providers with other protocols are not supported. Remote endpoints require HTTPS; localhost HTTP supports local models. Redirects are rejected to avoid forwarding credentials to another endpoint. Environment variables override `.env`. The file is re-read for every request, so a server restart is not needed after settings changes. An API key is required by this adapter even for a local provider; use the placeholder required by that local service.

The real key stays server-side: it is not included in JSON exports, browser config responses, or model prompts. `.gitignore` excludes `.env`; `.env.example` has placeholders only. Do not share the real file.

Enter original statements in the webpage, one complete statement per nonblank line. Prefix each person's clue with their name, and include puzzle-wide special rules as additional lines. Click **Assess & translate**. Only this action sends the current scene, metadata, and source statements to the configured provider.

The model must account for every line and returns one of:

- **Supported:** proposed formal expressions plus an explanation. The server validates the real parser/type system against the current map.
- **Ambiguous:** questions that must be resolved first.
- **Missing metadata:** requests for attributes or room information; no guessed genders or categories.
- **Unsupported:** a typed function proposal with exact semantics, required map data, and an example. Suggestions are never installed or executed.
- **Invalid:** the model claimed support but its output failed the existing language validator.

Only when every line is supported and all expressions validate does **Replace formal clues with translation** become available. Review first; applying replaces the formal editor and does not automatically solve. Any relevant edit makes the preview stale. Original statements and formal clues remain separate. Partial or unsupported translations are not silently applied.

Syntax/type validation is deterministic. Semantic equivalence remains an LLM assessment and can be wrong; review explanations and source statements. The solver cannot prove that natural-language meaning was preserved merely because a translated puzzle has a unique answer.

## Formal language

See `CLUE_LANGUAGE.md`, also available inside the webpage. Supports row/column constraints, rooms, furniture, exact offsets, all compass directions, named existential/universal quantifiers, counts, room occupancy, person/room tags, room numbers, arithmetic, parity, comparisons, and boolean combinations. The same variable binds the same person throughout a condition. No `eval`, dynamic function installation, or model-generated Python execution.

## Solver limits

The existing typed Formal clues AST is compiled to Google OR-Tools CP-SAT with fully reified predicates, integer counts, element lookups, and global all-different row/column constraints. A second solve excludes the complete first assignment (person positions and killer) to prove uniqueness or find another solution. Auxiliary variable assignments do not count as distinct answers. The budget is eight seconds total across compilation and both solve calls; each solve also has a 250,000-conflict limit. A timeout remains incomplete, even if one candidate exists. The UI's node statistic reports CP-SAT branches.

Every candidate is checked using the separate interpreter in `verifier.py`. The map, interface, translation workflow, and Formal clues syntax remain compatible. No LLM calls are needed for solving.

`valentines-day.json` reconstructs the supplied 9x9 map and 12 explicit formal clues. Import it to reproduce the regression case. Its unique solution is Aaliyah (3,8), Bastian (1,4), Carly (2,1), Dave (4,2), Eli (7,3), Felicity (9,7), Gabuiella (6,5), Hartley (5,9), Vernon (8,6). Felicity is the killer. The fixture preserves the screenshot's person identifier spelling. `test_cpsat.py` checks the paper conditions directly as well as compiler/interpreter equivalence. `valentines-result.json` contains the verified result.

## Checks

```powershell
python -m unittest -v
python browser_smoke.py
```

The optional browser smoke test uses installed Windows Chrome and a temporary local mock LLM provider; it makes no real paid API calls. It covers selection/context menus, shared IDs, empty assignment, room painting, solving, LLM preview/application, stale previews, unsupported proposals, and JSON round-tripping. The app listens on localhost for personal local use.
