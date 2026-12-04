-- DO NOT TOUCH without telling the directory team. (2017)
-- Tests: none
-------------------------------------------------------------------------------
-- dbo.usp_SyncUserProfiles
-- Nightly profile sync from the member directory export.
-- Called by: SQL Agent job Nightly_ProfileSync (02:15), after the export job
--            fills staging.UserProfileUpdate.
--
-- Change log
-- 2016-04-02  k.marsh     DIR-210   initial sync (email and about_me)
-- 2016-09-19  k.marsh     DIR-288   reject unknown users and bad emails
-- 2017-03-07  p.ndiaye    DIR-341   one row per user per run, latest wins
-- 2018-11-12  p.ndiaye    DIR-502   history rows for each changed field
-- 2020-06-30  r.osei      DIR-640   queue a notice when a profile changes
-- 2021-01-15  r.osei      hotfix    one notice per user per 24h
--
-- @AsOf is for backfills and test runs. Leave it NULL for the nightly run.
-- Returns ONE row: rows_updated, rows_rejected, notifications_queued
-------------------------------------------------------------------------------
IF OBJECT_ID('dbo.usp_SyncUserProfiles', 'P') IS NOT NULL
    DROP PROCEDURE dbo.usp_SyncUserProfiles;
GO
CREATE PROCEDURE dbo.usp_SyncUserProfiles
  @RunId UNIQUEIDENTIFIER = NULL, @AsOf DATETIME = NULL
AS
BEGIN
SET NOCOUNT ON;

DECLARE @err INT, @msg NVARCHAR(2000);
DECLARE @rows_updated INT, @rows_rejected INT, @notifications_queued INT;
SELECT @rows_updated = 0, @rows_rejected = 0, @notifications_queued = 0;

IF @RunId IS NULL SET @RunId = NEWID();
IF @AsOf IS NULL SET @AsOf = GETDATE();

CREATE TABLE #upd (
    StageId       INT            NOT NULL,
    UserId        INT            NULL,
    Username      NVARCHAR(64)   NULL,
    Email         NVARCHAR(200)  NULL,
    AboutMe       NVARCHAR(400)  NULL,
    IsValid       BIT            NOT NULL DEFAULT (1),
    RejectReason  VARCHAR(20)    NULL
);
CREATE TABLE #changed (UserId INT NOT NULL PRIMARY KEY);

-- emails are stored lower case (DIR-288)
INSERT INTO #upd (StageId, Username, Email, AboutMe)
SELECT s.StageId, LTRIM(RTRIM(s.Username)), LOWER(LTRIM(RTRIM(s.Email))), s.AboutMe
FROM staging.UserProfileUpdate s;
IF @@ERROR <> 0 GOTO ErrExit;

UPDATE u SET UserId = usr.id
FROM #upd u
JOIN dbo.[user] usr ON usr.username = u.Username;

--==== validate ====
UPDATE #upd SET IsValid = 0, RejectReason = 'UNKNOWN_USER'
WHERE UserId IS NULL;

-- "something@something.something". Good enough for the export. --km
UPDATE #upd SET IsValid = 0, RejectReason = 'BAD_EMAIL'
WHERE IsValid = 1
  AND Email IS NOT NULL
  AND Email NOT LIKE '%_@_%._%';

UPDATE u SET IsValid = 0, RejectReason = 'EMAIL_TAKEN'
FROM #upd u
WHERE u.IsValid = 1
  AND u.Email IS NOT NULL
  AND EXISTS (SELECT 1 FROM dbo.[user] o
              WHERE o.email = u.Email AND o.id <> u.UserId);

-- same user twice in one export: the latest StageId wins (DIR-341)
UPDATE u SET IsValid = 0, RejectReason = 'DUP_IN_FEED'
FROM #upd u
WHERE u.IsValid = 1
  AND EXISTS (SELECT 1 FROM #upd later
              WHERE later.UserId = u.UserId
                AND later.IsValid = 1
                AND later.StageId > u.StageId);
IF @@ERROR <> 0 GOTO ErrExit;

INSERT INTO dbo.UserProfileReject (RunId, StageId, Username, ReasonCode, RejectedAt)
SELECT @RunId, StageId, Username, RejectReason, @AsOf
FROM #upd
WHERE IsValid = 0;
SELECT @err = @@ERROR, @rows_rejected = @@ROWCOUNT;
IF @err <> 0 GOTO ErrExit;

--==== apply ====
-- a NULL in staging means "no change" for that column
DECLARE @uid INT, @em NVARCHAR(200), @about NVARCHAR(400);
DECLARE @old_em NVARCHAR(120), @old_about NVARCHAR(140);

DECLARE usr_cur CURSOR LOCAL FAST_FORWARD FOR
    SELECT UserId, Email, AboutMe
    FROM #upd
    WHERE IsValid = 1
    ORDER BY UserId, StageId;

OPEN usr_cur;
FETCH NEXT FROM usr_cur INTO @uid, @em, @about;
WHILE @@FETCH_STATUS = 0
BEGIN
    SELECT @old_em = email, @old_about = about_me
    FROM dbo.[user] WITH (UPDLOCK)
    WHERE id = @uid;

    SET @em = COALESCE(@em, @old_em);
    SET @about = LEFT(COALESCE(@about, @old_about), 140);   -- column is 140

    IF ISNULL(@em, N'') <> ISNULL(@old_em, N'')
       OR ISNULL(@about, N'') <> ISNULL(@old_about, N'')
    BEGIN
        INSERT INTO dbo.UserProfileHistory (UserId, RunId, FieldName, OldValue, NewValue, ChangedAt)
        SELECT @uid, @RunId, f.FieldName, f.OldValue, f.NewValue, @AsOf
        FROM (VALUES ('email',    CAST(@old_em AS NVARCHAR(400)),    CAST(@em AS NVARCHAR(400))),
                     ('about_me', CAST(@old_about AS NVARCHAR(400)), CAST(@about AS NVARCHAR(400)))
             ) AS f (FieldName, OldValue, NewValue)
        WHERE ISNULL(f.OldValue, N'') <> ISNULL(f.NewValue, N'');

        UPDATE dbo.[user]
        SET email = @em, about_me = @about
        WHERE id = @uid;
        SET @err = @@ERROR;
        IF @err <> 0
        BEGIN
            CLOSE usr_cur;
            DEALLOCATE usr_cur;
            GOTO ErrExit;
        END

        INSERT INTO #changed (UserId) VALUES (@uid);
    END

    FETCH NEXT FROM usr_cur INTO @uid, @em, @about;
END
CLOSE usr_cur;
DEALLOCATE usr_cur;

SELECT @rows_updated = COUNT(*) FROM #changed;

/*  first version, kept in case the cursor is too slow. DO NOT DELETE --km
UPDATE usr
SET usr.email    = COALESCE(u.Email, usr.email),
    usr.about_me = COALESCE(u.AboutMe, usr.about_me)
FROM dbo.[user] usr
JOIN #upd u ON u.UserId = usr.id
WHERE u.IsValid = 1;
SET @rows_updated = @@ROWCOUNT;   -- counted unchanged rows too
*/

--==== notify (DIR-640) ====
INSERT INTO dbo.OutboundNotification (RunId, UserId, Reason, Status, QueuedAt)
SELECT @RunId, c.UserId, 'PROFILE_CHANGED', 'QUEUED', @AsOf
FROM #changed c
-- one notice per user per 24h: people complained about the emails (hotfix 2021-01)
WHERE NOT EXISTS (SELECT 1
                  FROM dbo.OutboundNotification o
                  WHERE o.UserId = c.UserId
                    AND o.Status IN ('QUEUED', 'SENT')
                    AND o.QueuedAt >= DATEADD(HOUR, -24, @AsOf));
SELECT @err = @@ERROR, @notifications_queued = @@ROWCOUNT;
IF @err <> 0 GOTO ErrExit;

SELECT rows_updated         = @rows_updated,
       rows_rejected        = @rows_rejected,
       notifications_queued = @notifications_queued;
RETURN 0;

ErrExit:
    IF CURSOR_STATUS('local', 'usr_cur') >= -1 DEALLOCATE usr_cur;
    SET @msg = N'error ' + CAST(ISNULL(@err, -1) AS NVARCHAR(12));
    RAISERROR(N'usp_SyncUserProfiles failed: %s', 16, 1, @msg);
    RETURN 1;
END
GO
