# One row per Bottle

Every physical bottle is its own database row, linked to its Whiskey, with its own size, Level, price, state and optional Shelf. The alternative was a count per Whiskey and location. We chose explicit Bottles because Capture comes before placing (Bottles must exist before they have a place), because one Bottle of a Whiskey can be open and half full while another is still sealed, and because pouring, finishing and undoing need a specific Bottle to point at.

## Consequences

- The Bottle count of a Whiskey is a `COUNT` over its sealed and open Bottles, never a stored number.
- When and by whom a Bottle was added, opened and finished are columns of the Bottle; there is no event table. Tastings have their own rows (ADR 0004).
- A finished Bottle keeps its row, so its Tastings and the statistics stay.
