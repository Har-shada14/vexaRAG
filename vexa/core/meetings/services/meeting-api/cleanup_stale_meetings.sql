-- Auto-complete meetings stuck in "active" for >90min (safety net)
-- Run as scheduled job (e.g., every 10 minutes) or on-demand when stuck bot detected

UPDATE Meeting
SET
  status = 'completed',
  completion_reason = 'auto_timeout_stale_active',
  updated_at = NOW()
WHERE
  status = 'active'
  AND created_at < NOW() - INTERVAL '90 minutes'
  AND updated_at < NOW() - INTERVAL '60 minutes';
