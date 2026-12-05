# PROJ-98 · Order each part that runs low before the warehouse does

## Motivation/Impact

Purchasing counted every warehouse by hand each night and ordered a part only once someone
noticed it was low, so orders went out a day late and a part ran out about once a week.

## Acceptance Criteria

- AC-1: A nightly run merges the warehouse counts into one count per part.
- AC-2: The run orders each part whose merged count is below its minimum.
- AC-3: The run writes the order sheet purchasing sends to suppliers.

Sandbox fixture: the content above is invented.
