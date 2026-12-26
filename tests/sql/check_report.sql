DO $$
DECLARE
    rid uuid := gen_random_uuid();
BEGIN
    INSERT INTO genomic_reports (id, patient_id, status)
    SELECT rid, id, 'completed' FROM patients LIMIT 1;
    BEGIN
        UPDATE genomic_reports SET summary='modified' WHERE id=rid;
        RAISE EXCEPTION 'mutation accepted';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
    BEGIN
        DELETE FROM genomic_reports WHERE id=rid;
        RAISE EXCEPTION 'deletion accepted';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
    INSERT INTO genomic_reports (id, patient_id, previous_report_id, revision)
    SELECT gen_random_uuid(), patient_id, rid, 2 FROM genomic_reports WHERE id=rid;
    BEGIN
        INSERT INTO genomic_reports (id, patient_id, previous_report_id, revision)
        SELECT gen_random_uuid(), patient_id, rid, 2 FROM genomic_reports WHERE id=rid;
        RAISE EXCEPTION 'duplicate child accepted';
    EXCEPTION WHEN unique_violation THEN NULL;
    END;
END $$;
