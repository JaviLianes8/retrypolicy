# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.0]

- `Retry` policy with attempts, delay, geometric backoff and an optional `max_delay` cap.
- `retry` decorator and `call` helper, both with an injectable sleep.
- `RetryError`, chaining the last failure as its cause.
