#!/usr/bin/env python3
"""Write the lab's one dashboard, "The sale", as Grafana JSON. Run it after changing a panel:

  python3 monitoring/make-dashboard.py > monitoring/grafana/dashboards/the-sale.json
"""
import json

PANELS = [
    # title, unit, [(expression, legend)]
    ("Requests a second, by kind", "reqps",
     [('sum by (route) (rate(tickets_requests_total[30s]))', "{{route}}")]),
    ("How long the slowest 5% of requests take, by kind", "s",
     [('histogram_quantile(0.95, sum by (le, route) (rate(tickets_request_seconds_bucket[30s])))', "{{route}}")]),
    ("Tickets sold a second", "short",
     [('sum(rate(tickets_sold_total[30s]))', "tickets")]),
    ("Answers that were errors, a second", "short",
     [('sum(rate(tickets_requests_total{status=~"5.."}[30s]))', "errors")]),
    ("Copies of the app that answer", "short",
     [('count(up{job="app"} == 1)', "copies")]),
    ("Load balancer: machines it sends buyers to", "short",
     [('sum(haproxy_server_status{proxy="app", state="UP"})', "machines up")]),
    ("Database: rows it reads a second", "short",
     [('sum(rate(pg_stat_database_tup_returned{datname="tickets"}[30s]))', "rows read")]),
    ("Database: connections in use", "short",
     [('sum(pg_stat_activity_count{datname="tickets", state="active"})', "busy"),
      ('sum(pg_stat_activity_count{datname="tickets"})', "open")]),
    ("Cache: answers from the cache, and misses, a second", "short",
     [('rate(redis_keyspace_hits_total[30s])', "from the cache"), ('rate(redis_keyspace_misses_total[30s])', "misses")]),
    ("Queue: ticket jobs waiting", "short",
     [('sum(rabbitmq_queue_messages_ready)', "jobs waiting")]),
]

panels = []
for i, (title, unit, queries) in enumerate(PANELS):
    panels.append({
        "id": i + 1, "type": "timeseries", "title": title,
        "datasource": {"type": "prometheus", "uid": "prometheus"},
        "gridPos": {"h": 7, "w": 12, "x": 12 * (i % 2), "y": 7 * (i // 2)},
        "fieldConfig": {"defaults": {"unit": unit, "min": 0, "custom": {"lineWidth": 2, "fillOpacity": 8}}, "overrides": []},
        "options": {"legend": {"displayMode": "list", "placement": "bottom"}, "tooltip": {"mode": "multi"}},
        "targets": [{"refId": chr(65 + n), "expr": expr, "legendFormat": legend,
                     "datasource": {"type": "prometheus", "uid": "prometheus"}} for n, (expr, legend) in enumerate(queries)],
    })

print(json.dumps({
    "uid": "the-sale", "title": "The sale", "timezone": "browser", "schemaVersion": 39, "version": 1,
    "refresh": "5s", "time": {"from": "now-10m", "to": "now"}, "panels": panels,
}, indent=1))
