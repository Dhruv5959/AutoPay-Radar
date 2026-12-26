-- Q22 | Is there evidence for proceeding with volume analysis?
-- Stakeholder | Data governance
-- Input | v_master_05d
-- Eligibility | Active observations, evidence flags only
-- Method | Count eligible volume rows, unknown units, available estimates and publication approvals.
-- Limit | A gate check only. Comparable denominators require separate verification.
SELECT COUNT(*) AS active_rows, SUM(volume_eligible) AS volume_rows,
       SUM(volume_unit = 'unknown') AS unknown_units, COUNT(total_attempts_est) AS estimates,
       SUM(publication_ready) AS cleared_rows
FROM v_master_05d;
