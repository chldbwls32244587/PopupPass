-- Reconstructed for a dedicated test DB. Keep all previous redemptions.
BEGIN;
CREATE TABLE IF NOT EXISTS vouchers (code text PRIMARY KEY, redeemed_at timestamptz);
INSERT INTO vouchers(code)
SELECT prefix || '-' || lpad(n::text, 6, '0')
FROM (VALUES ('surge300',35254), ('surge375',22501), ('pool375',22501),
             ('fault',20000), ('base',20000), ('peak',20000),
             ('seed',20000), ('smoke',20000)) AS ranges(prefix, last_code)
CROSS JOIN LATERAL generate_series(1, last_code) AS numbers(n)
ON CONFLICT (code) DO NOTHING;
GRANT SELECT, UPDATE ON vouchers TO popup;
COMMIT;

SELECT split_part(code,'-',1) AS prefix, count(*) AS total,
       count(redeemed_at) AS used
FROM vouchers GROUP BY 1 ORDER BY 1;
