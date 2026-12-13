# Resource Tagging Policy

## Mandatory tags
Every cloud resource must carry three tags: team, environment and cost-center. The environment tag must be
prod, staging or dev. The cost-center tag uses the finance code of the owning team, such as CC-1001.

## Untagged resources
Spend without a team tag is reported as untagged. The resource creator has 5 working days to add the
missing tags. After 5 working days the FinOps team may stop an untagged dev or staging resource. Untagged
production resources are never stopped automatically; they are escalated to the platform lead.

## Tag ownership
The team lead of the owning team is accountable for tag accuracy. FinOps reviews the untagged cost report
every Monday.
