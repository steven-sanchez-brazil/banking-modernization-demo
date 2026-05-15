-- =============================================================================
-- SEED DE DEMO — Customer Products Inquiry
-- =============================================================================
-- PROPÓSITO: Script OPCIONAL para que evaluadores puedan reproducir la demo
--            end-to-end sin una BD bancaria real.
--
-- INSTRUCCIONES:
--   1. Crear BD local:       createdb bancademo_local
--   2. Ejecutar este script: psql -d bancademo_local -f docs/seed-demo.sql
--   3. Configurar .env:
--        POSTGRES_HOST=localhost
--        POSTGRES_DB=bancademo_local
--        POSTGRES_USER=<tu-usuario>
--        POSTGRES_SCHEMA=public
--
-- ADVERTENCIA: Datos FICTICIOS — sin información bancaria real.
-- NO usar en producción. Este script no forma parte del runtime.
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- =============================================================================
-- Tablas internas (schema del banco — opacas para la Lambda)
-- La Lambda NO lee estas tablas directamente; solo invoca el SP abajo.
-- =============================================================================

CREATE TABLE IF NOT EXISTS customers (
    id              UUID         DEFAULT uuid_generate_v4() PRIMARY KEY,
    document_number VARCHAR(50)  NOT NULL UNIQUE,
    customer_name   VARCHAR(200) NOT NULL,
    segment         VARCHAR(50)
);

CREATE TABLE IF NOT EXISTS products (
    id                  VARCHAR(50)  PRIMARY KEY,
    customer_id         UUID         NOT NULL REFERENCES customers(id),
    product_type        VARCHAR(30)  NOT NULL,  -- CREDIT_CARD|DEBIT_CARD|SAVINGS_ACCOUNT|CHECKING_ACCOUNT|LOAN|CDT|LOYALTY_PROGRAM
    status              VARCHAR(30)  NOT NULL,  -- ACTIVE|BLOCKED|INACTIVE|PENDING_ACTIVATION
    source_system       VARCHAR(50)  NOT NULL,
    currency            VARCHAR(10),
    brand               VARCHAR(30),
    last4               VARCHAR(4),
    credit_limit        NUMERIC(18,2),
    used_balance        NUMERIC(18,2),
    statement_date      DATE,
    linked_account      VARCHAR(50),
    account_number      VARCHAR(50),
    balance             NUMERIC(18,2),
    available_balance   NUMERIC(18,2),
    overdraft_limit     NUMERIC(18,2),
    original_amount     NUMERIC(18,2),
    outstanding_balance NUMERIC(18,2),
    installments_total  INTEGER,
    installments_paid   INTEGER,
    next_due_date       DATE,
    deposit_amount      NUMERIC(18,2),
    annual_rate         NUMERIC(6,4),
    opened_at           DATE,
    maturity_date       DATE,
    program_name        VARCHAR(100),
    miles_balance       BIGINT,
    miles_value_cop     NUMERIC(18,2),
    linked_card_last4   VARCHAR(4),
    last_accrual_date   DATE
);

-- =============================================================================
-- Stored Function: fn_get_customer_products
-- Ésta es la ÚNICA interfaz que la Lambda usa.
-- =============================================================================

CREATE OR REPLACE FUNCTION fn_get_customer_products(
    p_document_number  VARCHAR,
    p_product_types    TEXT[]   DEFAULT NULL,
    p_product_status   VARCHAR  DEFAULT 'ALL',
    p_include_pending  BOOLEAN  DEFAULT FALSE,
    p_include_balances BOOLEAN  DEFAULT TRUE,
    p_currency         VARCHAR  DEFAULT NULL
) RETURNS JSONB
LANGUAGE plpgsql
STABLE
AS $$
DECLARE
    v_customer      customers%ROWTYPE;
    v_products      JSONB;
BEGIN
    -- Buscar cliente por documento
    SELECT * INTO v_customer
    FROM customers
    WHERE document_number = p_document_number
    LIMIT 1;

    -- P0002 = no_data_found — capturado por la Lambda como CustomerNotFoundError
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Cliente no encontrado: %', p_document_number
            USING ERRCODE = 'P0002';
    END IF;

    -- Construir array de productos con filtros
    SELECT jsonb_agg(
        jsonb_build_object(
            'product_type',        p.product_type,
            'product_id',          p.id,
            'status',              p.status,
            'source_system',       p.source_system,
            'currency',            p.currency,
            'brand',               p.brand,
            'last4',               p.last4,
            'credit_limit',        CASE WHEN p_include_balances THEN p.credit_limit        ELSE NULL END,
            'used_balance',        CASE WHEN p_include_balances THEN p.used_balance        ELSE NULL END,
            'statement_date',      p.statement_date,
            'linked_account',      p.linked_account,
            'account_number',      p.account_number,
            'balance',             CASE WHEN p_include_balances THEN p.balance             ELSE NULL END,
            'available_balance',   CASE WHEN p_include_balances THEN p.available_balance   ELSE NULL END,
            'overdraft_limit',     p.overdraft_limit,
            'original_amount',     p.original_amount,
            'outstanding_balance', CASE WHEN p_include_balances THEN p.outstanding_balance ELSE NULL END,
            'installments_total',  p.installments_total,
            'installments_paid',   p.installments_paid,
            'next_due_date',       p.next_due_date,
            'deposit_amount',      CASE WHEN p_include_balances THEN p.deposit_amount      ELSE NULL END,
            'annual_rate',         p.annual_rate,
            'opened_at',           p.opened_at,
            'maturity_date',       p.maturity_date,
            'program_name',        p.program_name,
            'miles_balance',       CASE WHEN p_include_balances THEN p.miles_balance       ELSE NULL END,
            'miles_value_cop',     CASE WHEN p_include_balances THEN p.miles_value_cop     ELSE NULL END,
            'linked_card_last4',   p.linked_card_last4,
            'last_accrual_date',   p.last_accrual_date
        )
    ) INTO v_products
    FROM products p
    WHERE p.customer_id = v_customer.id
      -- Filtro por tipo de producto
      AND (p_product_types IS NULL OR array_length(p_product_types, 1) IS NULL
           OR p.product_type = ANY(p_product_types))
      -- Filtro por status
      AND (
          CASE
            WHEN p_product_status = 'ALL' AND p_include_pending = FALSE
                THEN p.status != 'PENDING_ACTIVATION'
            WHEN p_product_status = 'ALL' AND p_include_pending = TRUE
                THEN TRUE
            ELSE p.status = p_product_status
          END
      )
      -- Filtro por divisa (case-insensitive; NULL en producto no descarta)
      AND (p_currency IS NULL
           OR p.currency IS NULL
           OR UPPER(p.currency) = UPPER(p_currency));

    RETURN jsonb_build_object(
        'documentNumber', v_customer.document_number,
        'customerName',   v_customer.customer_name,
        'segment',        v_customer.segment,
        'totalProducts',  COALESCE(jsonb_array_length(v_products), 0),
        'byType',         (
            SELECT string_agg(pt || ':' || cnt::text, ',' ORDER BY pt)
            FROM (
                SELECT p2.product_type AS pt, COUNT(*) AS cnt
                FROM products p2
                WHERE p2.customer_id = v_customer.id
                  AND (p_product_types IS NULL OR array_length(p_product_types, 1) IS NULL
                       OR p2.product_type = ANY(p_product_types))
                GROUP BY p2.product_type
            ) sub
        ),
        'products',       COALESCE(v_products, '[]'::jsonb)
    );
END;
$$;

-- =============================================================================
-- DATOS SEED (ficticios)
-- =============================================================================

-- Cliente 1: 12345678 — PERSONAL — CREDIT_CARD + SAVINGS_ACCOUNT + LOAN + LOYALTY_PROGRAM
INSERT INTO customers (id, document_number, customer_name, segment)
VALUES ('a0000001-0000-0000-0000-000000000001', '12345678', 'Juan Pérez', 'PERSONAL')
ON CONFLICT DO NOTHING;

INSERT INTO products (id, customer_id, product_type, status, source_system, currency,
    brand, last4, credit_limit, used_balance, statement_date)
VALUES ('CC-001', 'a0000001-0000-0000-0000-000000000001',
    'CREDIT_CARD', 'ACTIVE', 'CORE_BANK', 'COP',
    'VISA', '1234', 5000000, 1200000, '2026-05-25')
ON CONFLICT DO NOTHING;

INSERT INTO products (id, customer_id, product_type, status, source_system, currency,
    account_number, balance, available_balance)
VALUES ('SA-001', 'a0000001-0000-0000-0000-000000000001',
    'SAVINGS_ACCOUNT', 'ACTIVE', 'CORE_BANK', 'COP',
    'SAV-001-001', 1500000, 1500000)
ON CONFLICT DO NOTHING;

INSERT INTO products (id, customer_id, product_type, status, source_system, currency,
    original_amount, outstanding_balance, installments_total, installments_paid, next_due_date)
VALUES ('LN-001', 'a0000001-0000-0000-0000-000000000001',
    'LOAN', 'ACTIVE', 'CORE_BANK', 'COP',
    20000000, 15600000, 36, 8, '2026-06-15')
ON CONFLICT DO NOTHING;

INSERT INTO products (id, customer_id, product_type, status, source_system, currency,
    program_name, miles_balance, miles_value_cop, linked_card_last4, last_accrual_date)
VALUES ('LP-001', 'a0000001-0000-0000-0000-000000000001',
    'LOYALTY_PROGRAM', 'ACTIVE', 'LOYALTY_PARTNER', 'COP',
    'LifeMiles', 15000, 375000, '1234', '2026-04-30')
ON CONFLICT DO NOTHING;

-- Cliente 2: 87654321 — PREMIUM — 2×CREDIT_CARD + CHECKING_ACCOUNT + CDT
INSERT INTO customers (id, document_number, customer_name, segment)
VALUES ('a0000002-0000-0000-0000-000000000002', '87654321', 'María López', 'PREMIUM')
ON CONFLICT DO NOTHING;

INSERT INTO products (id, customer_id, product_type, status, source_system, currency,
    brand, last4, credit_limit, used_balance, statement_date)
VALUES ('CC-002', 'a0000002-0000-0000-0000-000000000002',
    'CREDIT_CARD', 'ACTIVE', 'CORE_BANK', 'COP',
    'MASTERCARD', '5678', 10000000, 4200000, '2026-05-20')
ON CONFLICT DO NOTHING;

INSERT INTO products (id, customer_id, product_type, status, source_system, currency,
    brand, last4, credit_limit, used_balance, statement_date)
VALUES ('CC-003', 'a0000002-0000-0000-0000-000000000002',
    'CREDIT_CARD', 'BLOCKED', 'CORE_BANK', 'COP',
    'VISA', '9012', 3000000, 0, '2026-05-20')
ON CONFLICT DO NOTHING;

INSERT INTO products (id, customer_id, product_type, status, source_system, currency,
    account_number, balance, available_balance, overdraft_limit)
VALUES ('CA-001', 'a0000002-0000-0000-0000-000000000002',
    'CHECKING_ACCOUNT', 'ACTIVE', 'CORE_BANK', 'COP',
    'CHK-002-001', 8900000, 8900000, 2000000)
ON CONFLICT DO NOTHING;

INSERT INTO products (id, customer_id, product_type, status, source_system, currency,
    deposit_amount, annual_rate, opened_at, maturity_date)
VALUES ('CDT-001', 'a0000002-0000-0000-0000-000000000002',
    'CDT', 'ACTIVE', 'CORE_BANK', 'COP',
    50000000, 0.1250, '2026-06-30', '2027-06-30')
ON CONFLICT DO NOTHING;

-- Cliente 3: 99999999 — PYME — CHECKING_ACCOUNT + LOAN
INSERT INTO customers (id, document_number, customer_name, segment)
VALUES ('a0000003-0000-0000-0000-000000000003', '99999999', 'Empresa Demo SAS', 'PYME')
ON CONFLICT DO NOTHING;

INSERT INTO products (id, customer_id, product_type, status, source_system, currency,
    account_number, balance, available_balance, overdraft_limit)
VALUES ('CA-002', 'a0000003-0000-0000-0000-000000000003',
    'CHECKING_ACCOUNT', 'ACTIVE', 'CORE_BANK', 'COP',
    'CHK-003-001', 25000000, 25000000, 5000000)
ON CONFLICT DO NOTHING;

INSERT INTO products (id, customer_id, product_type, status, source_system, currency,
    original_amount, outstanding_balance, installments_total, installments_paid, next_due_date)
VALUES ('LN-002', 'a0000003-0000-0000-0000-000000000003',
    'LOAN', 'ACTIVE', 'CORE_BANK', 'COP',
    100000000, 85000000, 60, 5, '2026-06-01')
ON CONFLICT DO NOTHING;

-- Cliente 4: 11111111 — PERSONAL — DEBIT_CARD + SAVINGS_ACCOUNT
INSERT INTO customers (id, document_number, customer_name, segment)
VALUES ('a0000004-0000-0000-0000-000000000004', '11111111', 'Carlos Ramírez', 'PERSONAL')
ON CONFLICT DO NOTHING;

INSERT INTO products (id, customer_id, product_type, status, source_system, currency,
    brand, last4)
VALUES ('DB-001', 'a0000004-0000-0000-0000-000000000004',
    'DEBIT_CARD', 'ACTIVE', 'CORE_BANK', 'COP',
    'VISA', '3456')
ON CONFLICT DO NOTHING;

INSERT INTO products (id, customer_id, product_type, status, source_system, currency,
    account_number, balance, available_balance)
VALUES ('SA-002', 'a0000004-0000-0000-0000-000000000004',
    'SAVINGS_ACCOUNT', 'ACTIVE', 'CORE_BANK', 'COP',
    'SAV-004-001', 750000, 750000)
ON CONFLICT DO NOTHING;

-- Cliente 5: 55555555 — PERSONAL — sin productos (TotalProducts=0)
INSERT INTO customers (id, document_number, customer_name, segment)
VALUES ('a0000005-0000-0000-0000-000000000005', '55555555', 'Ana Torres', 'PERSONAL')
ON CONFLICT DO NOTHING;

-- =============================================================================
-- Verificación post-carga
-- =============================================================================

SELECT
    c.document_number,
    c.segment,
    COUNT(p.id) AS total_productos,
    string_agg(DISTINCT p.product_type, ',' ORDER BY p.product_type) AS tipos
FROM customers c
LEFT JOIN products p ON p.customer_id = c.id
GROUP BY c.document_number, c.segment
ORDER BY c.document_number;

-- Smoke test del SP
SELECT fn_get_customer_products('12345678') -> 'totalProducts' AS total_cliente_1;
-- Esperado: 4

SELECT fn_get_customer_products('55555555') -> 'totalProducts' AS total_cliente_5;
-- Esperado: 0

-- Test NOT_FOUND (debe lanzar P0002)
-- SELECT fn_get_customer_products('99999999_inexistente');
