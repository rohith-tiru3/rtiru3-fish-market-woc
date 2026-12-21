# Platform chosen and decision 001
[decisions.md](./decisions.md)
# Budget alert created (cloud) with a screenshot in docs/
[aws-budget-screenshot](./aws-budget-screenshot.png)
# Your own copy of the repo exists in your personal account, with a first commit pushed
[Link to Repo created with first commit](https://github.com/rohith-tiru3/rtiru3-fish-market-woc.git)


# The mock API answers and the stream replays on your machine
```bash
python3 scripts/mock_api.py
Fish Market mock API on http://localhost:8000 (Ctrl+C to stop)
  failure rate 5%
[mock-api] 127.0.0.1 "GET /prices?date=2024-07-06. HTTP/1.1" 400 -
[mock-api] 127.0.0.1 "GET /prices?date=2024-07-06 HTTP/1.1" 200 -

```

```bash
% python3 scripts/replay_stream.py --limit 5 
{"event_id": "E000389", "event_time": "2025-12-20T08:00:16", "event_type": "order_line_created", "order_id": "FM-L01293", "channel": "online", "store_id": "S01", "fish_id": "F07", "quantity": 1, "unit_price_gbp": 13.5}
{"event_id": "E001083", "event_time": "2025-12-20T08:00:36", "event_type": "order_line_created", "order_id": "FM-L00531", "channel": "online", "store_id": "S01", "fish_id": "F07", "quantity": 1, "unit_price_gbp": 13.5}
{"event_id": "E002555", "event_time": "2025-12-20T08:00:45", "event_type": "order_line_created", "order_id": "FM-L00995", "channel": "phone", "store_id": "S03", "fish_id": "F10", "quantity": 2, "unit_price_gbp": 9.98}
{"event_id": "E001459", "event_time": "2025-12-20T08:01:05", "event_type": "order_line_created", "order_id": "FM-L00813", "channel": "walk_in", "store_id": "S02", "fish_id": "F07", "quantity": 1, "unit_price_gbp": 13.5}
{"event_id": "E002316", "event_time": "2025-12-20T08:01:06", "event_type": "order_line_created", "order_id": "FM-L00175", "channel": "walk_in", "store_id": "S01", "fish_id": "F07", "quantity": 2, "unit_price_gbp": 13.5}
```
```bash
% curl "http://localhost:8000/prices?date=2024-07-06" 
{
  "date": "2024-07-06",
  "data": [
    {
      "fish_id": "F01",
      "fish": "Tuna",
      "price_gbp": 100.0,
      "valid_from": "2024-01-01",
      "valid_to": null
    },
    {
      "fish_id": "F02",
      "fish": "Marlin",
      "price_gbp": 100.0,
      "valid_from": "2024-01-01",
      "valid_to": null
    },
    {
      "fish_id": "F03",
      "fish": "Mackerel",
      "price_gbp": 8.0,
      "valid_from": "2024-01-01",
      "valid_to": "2024-12-31"
    },
    {
      "fish_id": "F04",
      "fish": "Sea Bass",
      "price_gbp": 18.0,
      "valid_from": "2024-01-01",
      "valid_to": "2024-12-31"
    },
    {
      "fish_id": "F05",
      "fish": "Carp",
      "price_gbp": 15.0,
      "valid_from": "2024-07-06",
      "valid_to": null
    },
    {
      "fish_id": "F06",
      "fish": "Trout",
      "price_gbp": 14.0,
      "valid_from": "2024-01-01",
      "valid_to": "2024-12-31"
    },
    {
      "fish_id": "F07",
      "fish": "Salmon",
      "price_gbp": 12.0,
      "valid_from": "2024-01-01",
      "valid_to": "2024-12-31"
    },
    {
      "fish_id": "F08",
      "fish": "Cod",
      "price_gbp": 10.0,
      "valid_from": "2024-01-01",
      "valid_to": "2024-12-31"
    },
    {
      "fish_id": "F09",
      "fish": "Sardines",
      "price_gbp": 4.5,
      "valid_from": "2024-01-01",
      "valid_to": "2024-12-31"
    },
    {
      "fish_id": "F10",
      "fish": "Haddock",
      "price_gbp": 9.5,
      "valid_from": "2024-01-01",
      "valid_to": "2024-12-31"
    }
  ]
}     
```

# Three suspected data problems noted in docs/first-look.md
[suspected data problems](./first-look.md)
