# 091. Daily log retention

Date: 2026-11-29

## Status

Accepted.

## Problem

The `daily` log channel writes one `YYYY-MM-DD.log` file per day and never removes old files, so `storage/logs` grows without bound. Laravel exposes `'days' => 14` on its daily channel for this.

## Alternatives

1. **Delete by file modification time.** Touching or restoring files changes their age, and clock skew across hosts makes results unpredictable.
2. **`TimedRotatingFileHandler(when="midnight", backupCount=days)`.** It names rotated files `base.log.YYYY-MM-DD` and rotates by renaming the active file, which conflicts with the existing `YYYY-MM-DD.log` naming and the driver's per-day path.
3. **Cron job, scheduler or background thread.** Adds moving parts and a second process or thread for a housekeeping task.
4. **Count-based pruning when the day's file is opened (chosen).** Mirrors Monolog's `RotatingFileHandler` `maxFiles`.

## Decision

- `DailyChannel` config gains `days: int = 14`, read from `LOG_DAILY_DAYS` in the default `LoggingConfig` and the example apps.
- After the channel opens today's file, it lists the files in the log directory whose names match `YYYY-MM-DD.log` and are a real calendar date, keeps today's file plus the newest others up to `days` files in total, and unlinks the rest. `days = 0` keeps everything.
- Today's file is always kept, even if future-dated files exist.
- A missing, non-numeric, empty or negative `days` falls back to 14.
- Pruning is best effort: a failure to list the directory or unlink a file (a concurrent worker removed it, permission denied) is ignored so logger boot never fails.
- Other files in the directory are never touched.

## Limitation

Pruning happens only when a `DailyChannel` is constructed. The channel computes its path once, so a long-running process does not switch files or prune at midnight; this happens on the next boot or channel construction. In-process daily rollover is not implemented here. Resolved by the 2026-11-29 amendment below.

## Validation

`tests/logging/test_daily_retention.py` covers keeping only the newest `days` files, custom and zero `days`, invalid and negative values, future-dated files not evicting today's file, non-dated and impossible-date names being ignored, and unlink failures not raising.

## 2026-11-29: In-process daily rollover

### Problem

A process that runs for weeks kept writing to the file dated its boot day and never pruned again, so files older than `days` survived until a restart.

### Alternatives

1. **Scheduler, cron or thread that prunes.** Rejected: it adds a second moving part, and deleting from outside can unlink a file the process still holds open.
2. **Roll over in `DailyChannel` level methods.** Rejected: `StackChannel` calls `channel.driver` directly and would bypass it.
3. **Roll over in the driver (chosen).** Every level method of `LogSingleDriver` goes through `change_format`, the one point both channels reach.

### Decision

- The `daily` driver is a new `LogDailyDriver(LogSingleDriver)`; `single` is unchanged.
- Before each write it compares today's date, in the logging timezone, with a cached date string. Same-day writes do nothing more.
- On a new date, under a lock with a second check inside it, it points the driver at the new `YYYY-MM-DD.log` and calls the channel's `prune_for_retention` once, then stores the date. Concurrent writers roll over once.
- `LogSingleDriver` now keeps its handler and closes the previous one when it replaces it, so no file handle outlives the day and none is duplicated.
- No scheduler, cron or thread.

### Validation

`tests/logging/test_daily_rollover.py` freezes time across midnight and checks the new file is written, the old handle is closed without duplicates, files beyond `days` are removed, `days = 0` keeps all, same-day writes never prune, and concurrent writes roll over once.
