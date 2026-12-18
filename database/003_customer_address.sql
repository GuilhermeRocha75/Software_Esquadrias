ALTER TABLE customers ADD COLUMN street_address text NOT NULL DEFAULT '',
    ADD COLUMN uf text NOT NULL DEFAULT '', ADD COLUMN customer_notes text NOT NULL DEFAULT '';
ALTER TABLE quotations ADD COLUMN customer_id uuid REFERENCES customers(id);
UPDATE quotations q SET customer_id=p.customer_id FROM projects p
WHERE q.project_id=p.id AND q.company_id=p.company_id;
ALTER TABLE quotations ALTER COLUMN customer_id SET NOT NULL, ALTER COLUMN project_id DROP NOT NULL;
CREATE INDEX ix_quote_customer_history ON quotations(company_id,customer_id,quotation_number DESC);
