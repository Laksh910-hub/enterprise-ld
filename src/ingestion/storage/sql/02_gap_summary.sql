SELECT g.case_id, g.skill, g.gap, g.urgency, f.as_of_date
FROM v_gap_summary g
JOIN v_feature_vectors f USING (case_id)
ORDER BY g.case_id, g.urgency DESC, g.skill;
