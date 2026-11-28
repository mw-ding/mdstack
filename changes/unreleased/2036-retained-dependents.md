---
type: fixed
issue: 2036
pr: 2122
date: 2026-11-28
box-skill: none
---

A `pr-merged` wake that `mdstack route` retains for the coordinator, because a dependent is not ready yet, no longer re-sends `build` to the builder lead for every dependent already handed off on each watcher pass: the retained record now carries a `forwarded` list, and a later pass hands off only a dependent that became ready since. `mdstack drain` now takes `wake/route.lock` before it renames the queue, so it waits for an in-flight route pass to write its unconsumed records back instead of returning nothing while route holds the queue as `queue.jsonl.route-*`.
