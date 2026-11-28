-- Whether Claude wrote a summary live or it is Claude's recorded answer for
-- the same facts (the live demo, K4). Null for a model that doesn't say, and
-- for every summary written before this column.
alter table summaries add column source text check (source in ('live', 'recorded'));
