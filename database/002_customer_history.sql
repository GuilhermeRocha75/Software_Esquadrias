ALTER TABLE companies ADD COLUMN next_customer bigint NOT NULL DEFAULT 0,
                      ADD COLUMN next_quotation bigint NOT NULL DEFAULT 0;
ALTER TABLE customers ADD COLUMN legacy_code text;
-- Preserve existing free-form codes as searchable aliases.
UPDATE customers SET legacy_code=client_code;
WITH classified AS (
    SELECT id,company_id,created_at,client_code,
           row_number() OVER (PARTITION BY company_id,client_code ORDER BY created_at,id) AS occurrence
    FROM customers
), missing AS (
    SELECT id,company_id,row_number() OVER (PARTITION BY company_id ORDER BY created_at,id) AS n
    FROM classified WHERE nullif(trim(client_code),'') IS NULL OR occurrence>1
), maxima AS (
    SELECT company_id,coalesce(max(client_code::bigint) FILTER (WHERE client_code ~ '^[0-9]{1,18}$'),0) AS n
    FROM customers GROUP BY company_id
) UPDATE customers c SET client_code=(m.n+x.n)::text FROM missing m JOIN maxima x USING(company_id) WHERE c.id=m.id;
UPDATE companies c SET next_customer=coalesce((SELECT max(k.client_code::bigint) FROM customers k
    WHERE k.company_id=c.id AND k.client_code ~ '^[0-9]{1,18}$'),0),
    next_quotation=coalesce((SELECT max(quotation_number) FROM quotations q WHERE q.company_id=c.id),0);
ALTER TABLE customers ALTER COLUMN client_code SET NOT NULL;
ALTER TABLE customers ADD UNIQUE(company_id,client_code);
ALTER TABLE projects ADD COLUMN work_code text NOT NULL DEFAULT '';
ALTER TABLE quotation_versions ADD COLUMN snapshot jsonb NOT NULL DEFAULT '{}';
CREATE TABLE quotation_documents (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    version_id uuid NOT NULL REFERENCES quotation_versions(id),
    kind text NOT NULL CHECK(kind IN ('orcamento','op-conferencia')),
    content bytea NOT NULL,
    input_snapshot jsonb NOT NULL,
    created_by uuid REFERENCES app_users(id),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_documents_version ON quotation_documents(version_id);
ALTER TABLE quotations ADD COLUMN creation_key uuid;
ALTER TABLE quotations ADD UNIQUE(company_id,creation_key);
