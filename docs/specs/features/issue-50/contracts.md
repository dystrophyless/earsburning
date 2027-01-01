# Contracts for #50

## Hacker News search (previous window)
- Endpoint: GET https://hn.algolia.com/api/v1/search_by_date, public API v1
- Parameters: query, tags=(story,comment), hitsPerPage=100, typoTolerance=false,
  numericFilters=created_at_i>{start},created_at_i<={end}
- Checked 2026-12/2027-01 with a generic query: both bounds are applied.
- Used: $.hits (list), $.nbHits (int), $.hits[*].objectID (str), $.hits[*].created_at_i (int),
  author, title, story_title, story_text, comment_text, points, num_comments (optional).
- Ignored: all other fields, including _highlightResult, _tags, created_at, parent_id,
  story_id, story_url, updated_at, exhaustiveNbHits.
- Unexpected shape: current window -> stale or unavailable; previous window -> no change for that name.
- Fixture: fixtures/hn-search-window.json (sanitized: ids, author and text replaced).
