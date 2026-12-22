# Rightsizing Policy

## When to downsize
A compute, database, container or cache resource is oversized when its average CPU stays between 5 and 25
percent over the last 14 days. Oversized resources are moved down one size at a time.

## Production safeguards
Production resources are only resized in the agreed maintenance window, Saturday 22:00 to Sunday 02:00 UTC.
A rollback plan to the previous size must be written down before the change.

## Review after resizing
The owning team watches CPU and memory for 7 days after a resize. If average CPU goes above 75 percent, the
resource returns to its previous size.
