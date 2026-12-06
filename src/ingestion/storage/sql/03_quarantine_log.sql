SELECT q.record_id, q.evaluated_at, entry.gate, entry.reason_codes
FROM v_quarantine_log q, UNNEST(q.gate_results) AS checks(entry)
WHERE len(entry.reason_codes) > 0
ORDER BY q.record_id, q.evaluated_at, entry.gate;
