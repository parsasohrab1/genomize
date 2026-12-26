DO $$
DECLARE
    a uuid := (SELECT id FROM sequencing_samples WHERE sample_id='a');
    b uuid := (SELECT id FROM sequencing_samples WHERE sample_id='b');
    job uuid := gen_random_uuid();
BEGIN
    IF (SELECT count(*) FROM variants WHERE pipeline_job_id IS NULL) <> 2
        OR (SELECT count(*) FROM pipeline_jobs WHERE NOT results_scoped) <> 4 THEN
        RAISE EXCEPTION 'legacy data changed';
    END IF;
    INSERT INTO pipeline_jobs (id, sample_id, results_scoped, priority, backend) VALUES (job, a, true, 'normal', 'celery');
    INSERT INTO variants (id, sample_id, pipeline_job_id, chromosome, position, ref_allele, alt_allele, variant_type)
    VALUES (gen_random_uuid(), a, job, '1', 42, 'A', 'G', 'SNP');
    BEGIN
        UPDATE variants SET sample_id=b WHERE pipeline_job_id=job;
        RAISE EXCEPTION 'wrong sample accepted';
    EXCEPTION WHEN foreign_key_violation THEN NULL;
    END;
    BEGIN
        UPDATE variants SET pipeline_job_id=NULL WHERE pipeline_job_id=job;
        RAISE EXCEPTION 'unassigned write accepted';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
    BEGIN
        INSERT INTO variants (id, sample_id, pipeline_job_id, chromosome, position, ref_allele, alt_allele, variant_type)
        VALUES (gen_random_uuid(), a, job, '1', 42, 'A', 'G', 'SNP');
        RAISE EXCEPTION 'duplicate accepted';
    EXCEPTION WHEN unique_violation THEN NULL;
    END;
END $$;
