INSERT INTO patients (id, external_id) VALUES (gen_random_uuid(), 'fixture');
INSERT INTO sequencing_samples (id, patient_id, sample_id, file_type, storage_path)
SELECT gen_random_uuid(), id, label, 'VCF', 'fixture'
FROM patients CROSS JOIN (VALUES ('a'), ('b')) AS labels(label);
INSERT INTO pipeline_jobs (id, sample_id, status)
SELECT gen_random_uuid(), id, 'completed' FROM sequencing_samples CROSS JOIN generate_series(1,2);
INSERT INTO variants (id, sample_id, chromosome, position, ref_allele, alt_allele, variant_type)
SELECT gen_random_uuid(), id, '1', 42, 'A', 'G', 'SNP' FROM sequencing_samples;
