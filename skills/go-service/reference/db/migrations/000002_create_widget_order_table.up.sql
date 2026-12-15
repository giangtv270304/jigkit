CREATE TABLE widget_order (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id INTEGER NOT NULL,
    idempotency_key VARCHAR(64) NOT NULL,
    widget_id UUID NOT NULL REFERENCES widget (id),
    amount NUMERIC(20, 2) NOT NULL CHECK (amount > 0),
    fee NUMERIC(20, 2) NOT NULL CHECK (fee >= 0),
    total NUMERIC(20, 2) NOT NULL CHECK (total = amount + fee),
    created_by VARCHAR(128) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX uniq_widget_order_idempotency_key ON widget_order (tenant_id, idempotency_key);
CREATE INDEX idx_widget_order_widget_id ON widget_order (widget_id);
CREATE INDEX idx_widget_order_tenant_created_at ON widget_order (tenant_id, created_at DESC);
