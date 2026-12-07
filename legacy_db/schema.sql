-------------------------------------------------------------------------------
-- Tables the nightly profile sync reads and writes (SQL Server).
-- Lab material: there is no database to connect to. These definitions are
-- what the old database looked like, so Claude can explain the procedure.
-- Collation of the old database: SQL_Latin1_General_CP1_CI_AS.
-------------------------------------------------------------------------------

-- The app's users. Same table the Flask app maps in app/models.py (User).
CREATE TABLE dbo.[user] (
    id                      INT            NOT NULL PRIMARY KEY,
    username                NVARCHAR(64)   NOT NULL UNIQUE,
    email                   NVARCHAR(120)  NOT NULL UNIQUE,
    password_hash           NVARCHAR(256)  NULL,
    about_me                NVARCHAR(140)  NULL,
    last_seen               DATETIME       NULL
);

-- Filled each night by the member directory export, truncated by the export
-- job before each load (never by the procedure).
CREATE TABLE staging.UserProfileUpdate (
    StageId                 INT            NOT NULL PRIMARY KEY,  -- load order
    Username                NVARCHAR(64)   NULL,
    Email                   NVARCHAR(200)  NULL,                  -- NULL = no change
    AboutMe                 NVARCHAR(400)  NULL,                  -- NULL = no change
    LoadedAt                DATETIME       NOT NULL DEFAULT (GETDATE())
);

-- One row per staging row the procedure refused.
CREATE TABLE dbo.UserProfileReject (
    RejectId                INT IDENTITY   NOT NULL PRIMARY KEY,
    RunId                   UNIQUEIDENTIFIER NOT NULL,
    StageId                 INT            NOT NULL,
    Username                NVARCHAR(64)   NULL,
    ReasonCode              VARCHAR(20)    NOT NULL,  -- UNKNOWN_USER, BAD_EMAIL, EMAIL_TAKEN, DUP_IN_FEED
    RejectedAt              DATETIME       NOT NULL
);

-- One row per changed field.
CREATE TABLE dbo.UserProfileHistory (
    HistoryId               INT IDENTITY   NOT NULL PRIMARY KEY,
    UserId                  INT            NOT NULL REFERENCES dbo.[user] (id),
    RunId                   UNIQUEIDENTIFIER NOT NULL,
    FieldName               VARCHAR(30)    NOT NULL,  -- email, about_me
    OldValue                NVARCHAR(400)  NULL,
    NewValue                NVARCHAR(400)  NULL,
    ChangedAt               DATETIME       NOT NULL
);

-- Notices sent to users by the mailer job. Status: QUEUED, SENT, FAILED.
CREATE TABLE dbo.OutboundNotification (
    NotificationId          INT IDENTITY   NOT NULL PRIMARY KEY,
    RunId                   UNIQUEIDENTIFIER NULL,
    UserId                  INT            NOT NULL REFERENCES dbo.[user] (id),
    Reason                  VARCHAR(30)    NOT NULL,  -- PROFILE_CHANGED
    Status                  VARCHAR(10)    NOT NULL,
    QueuedAt                DATETIME       NOT NULL
);
