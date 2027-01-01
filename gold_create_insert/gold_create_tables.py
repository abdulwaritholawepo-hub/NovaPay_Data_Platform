import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sqlalchemy import text
from analytics_database.analytics_DB_connection import analytics_database_engine_connection

engine = analytics_database_engine_connection()
with engine.begin() as conn:
        conn.execute(text("""
             IF NOT EXISTS(SELECT * FROM sys.schemas WHERE name='gold')
             BEGIN
             EXEC('CREATE SCHEMA gold')
             END
             """))





with engine.begin() as conn:
    conn.execute(text(
        """
        IF OBJECT_ID('gold.dim_customer', 'U') IS NULL
        BEGIN
        CREATE TABLE gold.dim_customer(
    customer_key INT IDENTITY (1,1) PRIMARY KEY NOT NULL,
    customer_id INT NOT NULL,
    account_number VARCHAR(20) NOT NULL,
    first_name VARCHAR(50) NOT NULL,
    last_name VARCHAR(50) NOT NULL,
    full_name VARCHAR(101) NOT NULL,
    customer_initials VARCHAR(2) NOT NULL,
    gender VARCHAR(10) NOT NULL,
    date_of_birth DATE NULL,
    age INT NULL,
    is_adult BIT NULL,
    eligibility VARCHAR(30) NULL,
    customer_segment VARCHAR(30) NULL,
    phone_number VARCHAR(20) NULL,
    email_domain VARCHAR(100) NULL,
    duplicate_email VARCHAR(20) NOT NULL,
    account_status VARCHAR(20) NULL,
    wallet_balance DECIMAL(18, 2) NOT NULL,
    wallet_segment VARCHAR(30) NULL,
    risk_level VARCHAR(20) NULL,
    risk_flag VARCHAR(20) NOT NULL,
    created_at DATETIME2 NULL,
    account_tenure_days INT NULL,
    customer_lifetime_stage VARCHAR(30) NULL,
    valid_from DATETIME2 NOT NULL,
    valid_to DATETIME2 NULL,
    is_current BIT NOT NULL

)
END

        """
        ))

    
with engine.begin() as conn:
    conn.execute(
        text("""
        IF OBJECT_ID('gold.dim_merchant','U') IS NULL
BEGIN
        CREATE TABLE gold.dim_merchant(
        merchant_key INT IDENTITY (1,1) PRIMARY KEY NOT NULL,
        merchant_id INT NOT NULL,
        account_number VARCHAR(20) NOT NULL,
        merchant_name VARCHAR(150) NULL,
        category VARCHAR(100) NULL,
        segment VARCHAR(100) NULL,
        email VARCHAR(255) NULL,
        email_domain VARCHAR(100) NULL,
        duplicate_email VARCHAR(20) NULL,
        phone_number VARCHAR(20) NULL,
        city VARCHAR(100) NULL,
        state VARCHAR(100) NULL,
        location VARCHAR(200) NULL,
        merchant_status VARCHAR(30) NULL,
        is_active BIT NULL,
        created_at DATETIME2 NULL,
        merchant_tenure_days INT NULL,
        tenure_category VARCHAR(50) NULL,
        valid_from DATETIME2 NULL,
        valid_to DATETIME2 NULL,
        is_current BIT NULL
    )
END
        """))

with engine.begin() as conn:
    conn.execute(
        text("""
        IF OBJECT_ID('gold.dim_date', 'U') IS NULL
BEGIN
	CREATE TABLE gold.dim_date(
		date_key INT IDENTITY (1,1) PRIMARY KEY NOT NULL,
		full_date DATE UNIQUE NOT NULL,
		day INT NOT NULL,
		day_name VARCHAR(10) NOT NULL,
		day_of_week INT not null,
		week_of_year int not null,
		month int not null,
		month_name varchar(10) not null,
		quarter int not null,
		quarter_name varchar(2) not null,
		year int not null
	)
END
        """))

with engine.begin() as conn:
    conn.execute(
        text("""
        
        IF OBJECT_ID ('gold.fact_transaction', 'U') IS NULL
BEGIN
    CREATE TABLE gold.fact_transaction(
    transaction_key INT IDENTITY (1,1) PRIMARY KEY NOT NULL,
    transaction_id INT NOT NULL,
    sender_customer_key INT NOT NULL,
    receiver_customer_key INT NULL,
    receiver_merchant_key INT NULL,
    date_key INT NOT NULL,
    amount DECIMAL (18,2) NOT NULL,
    currency VARCHAR(10) NOT NULL,
    receiver_type VARCHAR(20) NOT NULL,
    payment_method VARCHAR(30) NOT NULL,
    transaction_category VARCHAR(30) NOT NULL,
    transaction_direction VARCHAR(10) NOT NULL,
    status VARCHAR(20) NOT NULL,
    reference_number VARCHAR(100) UNIQUE NOT NULL,
    narration VARCHAR(255) null,
    created_at DATETIME2 NOT NULL,

    CONSTRAINT FK_fact_transaction_sender_customer FOREIGN KEY (sender_customer_key)
    REFERENCES gold.dim_customer(customer_key),
    
    CONSTRAINT FK_fact_transaction_receiver_customer FOREIGN KEY (receiver_customer_key)
    REFERENCES gold.dim_customer(customer_key),

    CONSTRAINT FK_fact_transaction_receiver_merchant FOREIGN KEY (receiver_merchant_key)
    REFERENCES gold.dim_merchant(merchant_key),


    CONSTRAINT FK_fact_transaction_date FOREIGN KEY (date_key)
    REFERENCES gold.dim_date(date_key)
)
END
        """))

with engine.begin() as conn:
    conn.execute(
    text("""
        IF OBJECT_ID ('gold.customer_baseline_run', 'U') IS NULL
    BEGIN 
        CREATE TABLE gold.customer_baseline_run(
        baseline_run_id UNIQUEIDENTIFIER primary key,
        status varchar(20) not null check(status in ('IN_PROGRESS', 'COMPLETED', 'FAILED')),
        started_at datetime2 not null,
        completed_at datetime2 null,
        failed_at  datetime2 null,
        failure_reason varchar(2000) null,
        expected_customer_count int null check( expected_customer_count >= 0),
        loaded_customer_count int check(loaded_customer_count >=0)
        )
    END
    """))

with engine.begin() as conn:
     conn.execute(text("""
          IF OBJECT_ID('gold.customer_baseline_control', 'U') IS NULL
BEGIN
    CREATE TABLE gold.customer_baseline_control
    (
        control_id TINYINT NOT NULL
            CONSTRAINT PK_customer_baseline_control PRIMARY KEY,

        active_baseline_run_id UNIQUEIDENTIFIER NOT NULL,

        updated_at DATETIME2 NOT NULL,

        CONSTRAINT FK_customer_baseline_control_run
            FOREIGN KEY (active_baseline_run_id)
            REFERENCES gold.customer_baseline_run(baseline_run_id),

        CONSTRAINT CK_customer_baseline_control_single_row
            CHECK (control_id = 1)
    )
END
          """))

with engine.begin() as conn:
     conn.execute(
          text("""
            IF OBJECT_ID ('gold.customer_baseline_checkpoint', 'U') IS NULL
        BEGIN
            CREATE TABLE gold.customer_baseline_checkpoint(
            baseline_run_id UNIQUEIDENTIFIER not null REFERENCES gold.customer_baseline_run(baseline_run_id),
            customer_id int not null ,
            baseline_event_sequence bigint not null check(baseline_event_sequence >= 0),
            captured_at datetime2 not null,
            CONSTRAINT PK_customer_baseline_checkpoint
            PRIMARY KEY (baseline_run_id, customer_id)
            )
        END
          """))

with engine.begin() as conn:
     conn.execute(
          text("""
                IF OBJECT_ID ('gold.customer_incremental_checkpoint', 'U') IS NULL
            BEGIN
            CREATE TABLE gold.customer_incremental_checkpoint(
                customer_id int primary key,
                last_event_sequence bigint not null check(last_event_sequence >= 0),
                updated_at datetime2(7) not null default sysutcdatetime()
            
            )
            END
            """))

with engine.begin() as conn:
     conn.execute(
          text("""
                IF OBJECT_ID ('gold.customer_event_failure_log', 'U') IS NULL
                BEGIN
                CREATE TABLE gold.customer_event_failure_log(
                failed_id BIGINT IDENTITY(1,1) PRIMARY KEY,
                customer_id int not null,
                event_id bigint not null UNIQUE,
                event_sequence bigint not null check(event_sequence > 0),
                error_category VARCHAR(50) not null,
                error_message nvarchar(max) not null,
                retry_count int not null default 0 check(retry_count >= 0),
                first_failed_at datetime2(7) not null,
                last_failed_at datetime2(7) not null,
                resolution_status varchar(30) not null default 'OPEN' check (resolution_status in ('OPEN', 'RETRYING','RESOLVED','FAILED', 'ABANDONED' ))
                )
                END
          """))

with engine.begin() as conn:

    conn.execute(
        text("""
                IF OBJECT_ID ('gold.customer_event_retry_history', 'U') IS NULL
                BEGIN
                CREATE TABLE gold.customer_event_retry_history(
                retry_history_id bigint identity(1,1) primary key,
                event_id bigint not null, 
                attempt_number int not null check(attempt_number > 0) ,
                error_category varchar(50) null,
                error_message nvarchar(max) null,
                attempted_at datetime2(7) NOT NULL,
                retry_outcome varchar(30) not null, CHECK(retry_outcome in('FAILED', 'SUCCEEDED', 'IN_PROGRESS')),
                unique (event_id, attempt_number),
                CONSTRAINT FK_event_id
                    FOREIGN KEY (event_id)
                    REFERENCES gold.customer_event_failure_log(event_id)
                )
                END
          """))


with engine.begin() as conn:
    conn.execute(
        text("""
            IF OBJECT_ID('gold.merchant_baseline_run', 'U') IS NULL
            BEGIN
                CREATE TABLE gold.merchant_baseline_run(
                    baseline_run_id UNIQUEIDENTIFIER PRIMARY KEY,
                    status VARCHAR(20) NOT NULL
                        CHECK(status IN ('IN_PROGRESS', 'COMPLETED', 'FAILED')),
                    started_at DATETIME2 NOT NULL,
                    completed_at DATETIME2 NULL,
                    failed_at DATETIME2 NULL,
                    failure_reason VARCHAR(2000) NULL,
                    expected_merchant_count INT NULL
                        CHECK(expected_merchant_count >= 0),
                    loaded_merchant_count INT
                        CHECK(loaded_merchant_count >= 0)
                )
            END
        """)
    )


with engine.begin() as conn:
    conn.execute(
        text("""
            IF OBJECT_ID('gold.merchant_baseline_control', 'U') IS NULL
            BEGIN
                CREATE TABLE gold.merchant_baseline_control
                (
                    control_id TINYINT NOT NULL
                        CONSTRAINT PK_merchant_baseline_control PRIMARY KEY,

                    active_baseline_run_id UNIQUEIDENTIFIER NOT NULL,

                    updated_at DATETIME2 NOT NULL,

                    CONSTRAINT FK_merchant_baseline_control_run
                        FOREIGN KEY (active_baseline_run_id)
                        REFERENCES gold.merchant_baseline_run(baseline_run_id),

                    CONSTRAINT CK_merchant_baseline_control_single_row
                        CHECK (control_id = 1)
                )
            END
        """)
    )


with engine.begin() as conn:
    conn.execute(
        text("""
            IF OBJECT_ID('gold.merchant_baseline_checkpoint', 'U') IS NULL
            BEGIN
                CREATE TABLE gold.merchant_baseline_checkpoint(
                    baseline_run_id UNIQUEIDENTIFIER NOT NULL
                        REFERENCES gold.merchant_baseline_run(baseline_run_id),

                    merchant_id INT NOT NULL,

                    baseline_event_sequence BIGINT NOT NULL
                        CHECK(baseline_event_sequence >= 0),

                    captured_at DATETIME2 NOT NULL,

                    CONSTRAINT PK_merchant_baseline_checkpoint
                        PRIMARY KEY (baseline_run_id, merchant_id)
                )
            END
        """)
    )

with engine.begin() as conn:
    conn.execute(
        text("""
        IF OBJECT_ID('gold.merchant_incremental_checkpoint', 'U') IS NULL
        BEGIN
                    CREATE TABLE gold.merchant_incremental_checkpoint (
                        merchant_id INT NOT NULL,
                        last_event_sequence BIGINT NOT NULL,
                        updated_at DATETIME2 NOT NULL
                            CONSTRAINT DF_merchant_incremental_checkpoint_updated_at
                            DEFAULT SYSUTCDATETIME(),

                        CONSTRAINT PK_merchant_incremental_checkpoint
                            PRIMARY KEY (merchant_id),

                        CONSTRAINT CK_merchant_incremental_checkpoint_sequence
                            CHECK (last_event_sequence >= 0)
                    );
        END
                """)
    )
