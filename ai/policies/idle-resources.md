# Idle Resource Policy

## Definition of idle
A resource is idle when its average CPU stays below 5 percent over the last 14 days.

## Stopping idle resources
An idle resource (average CPU below 5 percent over the last 14 days) should be stopped as soon as its team
lead approves the recommendation. Idle resources are stopped, not deleted. A snapshot or backup is taken
before stopping a database.

## Deleting stopped resources
A stopped resource is deleted only after 30 days without any request to restart it.

## Exceptions
Disaster recovery standby resources are exempt from idle stopping if they carry the tag purpose with the
value dr-standby.
