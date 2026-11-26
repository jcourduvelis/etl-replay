select id, note, length(note) as len from {{ ref('raw_notes') }}
