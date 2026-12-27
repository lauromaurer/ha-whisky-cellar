# Locations are Shelves, not exact spots

A Bottle's location is a Shelf of a Cabinet ("Cabinet, Shelf 2") or none (not placed). The app does not track where on the Shelf a Bottle stands: the Shelf is enough to find a bottle by eye, and keeping exact spots up to date after every glass is work nobody would do at the cabinet. Cabinets differ in layout, and so do the levels within one, so each Shelf has its own capacity and an optional name instead of a uniform "shelves × bottles per shelf".

## Consequences

- The order of Bottles on a Shelf means nothing.
- Capacity is checked in the backend, inside the same transaction as the move.
- A Cabinet is saved with all its Shelves, top first. A Shelf cannot be deleted while Bottles stand on it, nor made smaller than its content.
- An open Bottle keeps its place. Finishing a Bottle frees its place but remembers it; undo returns it there if there is still room, otherwise the Bottle is not placed.
- Counts stay `COUNT`s over Bottles (ADR 0001); a Shelf stores no count.
