# Bottles without a product picture are measured from photos all around

Many shops and some distilleries turn the app away, so not every Whisky gets a product picture (ADR 0007). The user can take 8 to 12 photos while turning the bottle on a table.

A round bottle keeps its outline while it turns and its labels move. So an edge on both sides of the axis in every photo is the outline, whatever is in the background (`around.py`). With outline and camera position known, each photo is unrolled, and neighbouring photos are joined where their print matches. The AI only says roughly where the bottle is and where the labels are on the unrolled picture; the measuring is plain calculation with numpy.

Only labels and cap come from the photos. Glass and whisky show the user's room in photos, so they are drawn as in ADR 0006, in the measured shape.

## Considered

- General photogrammetry or neural 3D reconstruction: fails on glass, needs a graphics card or a paid service, and the level could not move.
- Letting the AI estimate everything from eight photos: its positions are off by a few percent, which is what made labels sit wrongly before.

## Consequences

- Round bottles only. The AI recognises square ones and the job stops.
- Eight photos are the minimum: with six, neighbours share too little to be joined.
- The work takes about 20 seconds on a laptop and a few minutes on a small computer, in the background.
- Photos are used in the resolution of the camera because their notes contain the lens; copies for the AI have no notes (no place). All are deleted afterwards.
