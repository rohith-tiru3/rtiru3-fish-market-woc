# Module 10: Streaming

**Optional** · about 3 hours

## Why this matters

On a busy Saturday before Christmas, yesterday's numbers are too late. The fish market wants to see sales per shop as they happen, so it can move stock between shops. That needs events, not files. This answers business question 6.

## You will learn to

- publish events to a topic and consume them independently (pub/sub, Foundations Part 1)
- land a stream into bronze safely
- aggregate events in time windows using event time, not arrival time
- handle restarts without duplicates

## Tasks

1. **Run a broker.**
   - Local: Redpanda or Kafka in Docker (Redpanda is a single container and speaks the Kafka protocol).
   - Azure: Event Hubs (it has a Kafka-compatible endpoint). AWS: Kinesis Data Streams or MSK.
2. **Create a topic** `order-events` with a few partitions. Choose a message key (for example `store_id`) and explain the choice.
3. **Produce.** Pipe `scripts/replay_stream.py` into a producer, for example a short Python script using `confluent-kafka`, or replace the `emit` function in the script. Use `--speed 600` for a fast replay.
4. **Land the stream in bronze.** A consumer writes events to bronze in small batches, keyed by `event_id` so a replayed event is not stored twice.
5. **Answer question 6.** Units sold per store in 15-minute windows, by `event_time`. Tools: Spark Structured Streaming, Flink, ksqlDB, or a Python consumer that maintains tumbling windows.
6. **Late and duplicate events.** Replay with `--late-rate 0.05 --duplicate-rate 0.02 --seed 1`: some events now arrive up to 30 minutes after their `event_time` (change it with `--max-delay`), and some arrive twice with the same `event_id`. Decide how late an event may arrive and still count (a watermark), deduplicate on `event_id`, and show your results match a clean replay.
7. **Show it live.** A simple view that refreshes while the replay runs: a terminal table, a notebook chart, or a dashboard tile.

## Done when

- [ ] Events flow from the replay script through a topic to at least one consumer
- [ ] Events land in bronze without duplicates, even after a consumer restart
- [ ] 15-minute units per store are computed by event time
- [ ] Replaying events twice does not change the answer
- [ ] Decision record for broker and processing choice

## Stretch

- Add a second, independent consumer (for example, a low-stock alert) to show producers and consumers are decoupled.
- Join the stream with `dim_fish` to compute revenue as well as units.

## Submit in Google Classroom

A short screen recording or screenshots of the live per-store view while the replay runs.

## Resources

- Redpanda quickstart: <https://docs.redpanda.com/current/get-started/quick-start/>
- Apache Kafka quickstart: <https://kafka.apache.org/quickstart>
- confluent-kafka Python client: <https://docs.confluent.io/kafka-clients/python/current/overview.html>
- Event Hubs for Kafka: <https://learn.microsoft.com/azure/event-hubs/azure-event-hubs-kafka-overview>
- Kinesis Data Streams: <https://docs.aws.amazon.com/streams/latest/dev/introduction.html>
- Spark Structured Streaming: <https://spark.apache.org/docs/latest/streaming/index.html>
