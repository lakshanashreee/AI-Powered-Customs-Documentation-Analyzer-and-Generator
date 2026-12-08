using System.Security.Cryptography;
using System.Text;
using Microsoft.Data.Sqlite;

namespace CrossBorderReady.Api.Data;

public record DbStatusResult(
    bool Connected,
    string Path,
    int UserCount,
    int ReportsCount,
    List<string> Tables,
    string? ErrorMessage
);

public static class DatabaseInitializer
{
    private static readonly string ResolvedDataDir = ResolveDataDir();
    private static readonly string ResolvedUsersDbPath = Path.Combine(ResolvedDataDir, "crossborder_users.db");
    private static readonly string ResolvedAdminDbPath = Path.Combine(ResolvedDataDir, "crossborder_admin.db");
    private static readonly string LegacyDbPath = ResolveLegacyDbPath();

    public static string UsersDbPath => ResolvedUsersDbPath;
    public static string AdminDbPath => ResolvedAdminDbPath;
    public static string DbPath => ResolvedUsersDbPath;
    public static string UsersConnectionString => $"Data Source={ResolvedUsersDbPath}";
    public static string AdminConnectionString => $"Data Source={ResolvedAdminDbPath}";
    public static string ConnectionString => UsersConnectionString;

    private static string ResolveDataDir()
    {
        var envPath = Environment.GetEnvironmentVariable("CROSSBORDER_DB_PATH");
        if (!string.IsNullOrWhiteSpace(envPath))
        {
            var envDir = Path.GetDirectoryName(envPath);
            if (!string.IsNullOrWhiteSpace(envDir))
            {
                if (!Directory.Exists(envDir)) Directory.CreateDirectory(envDir);
                return envDir;
            }
        }

        // 1. Running inside project source directory (Backend/CrossBorderReady.Api)
        var currentDir = Directory.GetCurrentDirectory();
        if (File.Exists(Path.Combine(currentDir, "CrossBorderReady.Api.csproj")))
        {
            var projectData = Path.Combine(currentDir, "Data");
            if (!Directory.Exists(projectData)) Directory.CreateDirectory(projectData);
            return projectData;
        }

        // 2. Running from repository root
        var rootBackendDir = Path.Combine(currentDir, "Backend", "CrossBorderReady.Api");
        if (!Directory.Exists(rootBackendDir))
        {
            rootBackendDir = Path.Combine(currentDir, "backend", "CrossBorderReady.Api");
        }
        if (Directory.Exists(rootBackendDir))
        {
            var rootBackendData = Path.Combine(rootBackendDir, "Data");
            if (!Directory.Exists(rootBackendData)) Directory.CreateDirectory(rootBackendData);
            return rootBackendData;
        }

        // 3. Running from bin/Debug/net10.0, step up to project source Data folder
        try
        {
            var stepUp = Path.GetFullPath(Path.Combine(AppContext.BaseDirectory, "..", "..", "..", "Data"));
            var stepUpProject = Path.GetFullPath(Path.Combine(AppContext.BaseDirectory, "..", "..", ".."));
            if (File.Exists(Path.Combine(stepUpProject, "CrossBorderReady.Api.csproj")))
            {
                if (!Directory.Exists(stepUp)) Directory.CreateDirectory(stepUp);
                return stepUp;
            }
        }
        catch { }

        // 4. Fallback
        var baseDataDir = Path.Combine(AppContext.BaseDirectory, "Data");
        if (!Directory.Exists(baseDataDir)) Directory.CreateDirectory(baseDataDir);
        return baseDataDir;
    }

    private static string ResolveLegacyDbPath()
    {
        var envPath = Environment.GetEnvironmentVariable("CROSSBORDER_DB_PATH");
        if (!string.IsNullOrWhiteSpace(envPath)) return envPath;
        return Path.Combine(ResolvedDataDir, "crossborder.db");
    }

    public static void Initialize()
    {
        if (!Directory.Exists(ResolvedDataDir))
        {
            Directory.CreateDirectory(ResolvedDataDir);
        }

        // 1. Initialize Separate Users Database (2 User Credentials + User ShipperProfiles + Active User Reports + FAQs)
        using (var userConn = new SqliteConnection(UsersConnectionString))
        {
            userConn.Open();
            using var userCmd = userConn.CreateCommand();
            userCmd.CommandText = @"
                PRAGMA journal_mode = WAL;
                PRAGMA foreign_keys = ON;

                CREATE TABLE IF NOT EXISTS Users (
                    Id TEXT PRIMARY KEY,
                    Email TEXT UNIQUE NOT NULL,
                    PasswordHash TEXT NOT NULL,
                    Salt TEXT NOT NULL,
                    FullName TEXT NOT NULL,
                    Role TEXT NOT NULL,
                    JobTitle TEXT NOT NULL,
                    PhoneNumber TEXT NOT NULL DEFAULT '',
                    PreferredLanguage TEXT NOT NULL DEFAULT 'English (United States)',
                    TimeZone TEXT NOT NULL DEFAULT '(GMT+00:00) London',
                    CreatedAt TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS ShipperProfiles (
                    Id TEXT PRIMARY KEY,
                    UserId TEXT NOT NULL DEFAULT '',
                    CompanyName TEXT NOT NULL,
                    BrokerAccountNumber TEXT NOT NULL,
                    CompanyAddress TEXT NOT NULL,
                    Country TEXT NOT NULL,
                    EoriNumber TEXT NOT NULL,
                    Ein TEXT NOT NULL,
                    IecGstNumber TEXT NOT NULL,
                    DefaultShipperName TEXT NOT NULL,
                    DefaultShipperContact TEXT NOT NULL,
                    DefaultCurrency TEXT NOT NULL,
                    DefaultIncoterms TEXT NOT NULL,
                    DefaultCountryOfOrigin TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS ValidationReports (
                    ReportId TEXT PRIMARY KEY,
                    ShipmentId TEXT NOT NULL,
                    InvoiceName TEXT NOT NULL,
                    GeneratedDateTime TEXT NOT NULL,
                    Route TEXT NOT NULL,
                    Status TEXT NOT NULL,
                    IssuesCount INTEGER NOT NULL,
                    ReadinessScore INTEGER NOT NULL,
                    CriticalIssues INTEGER NOT NULL DEFAULT 0,
                    Warnings INTEGER NOT NULL DEFAULT 0,
                    PassedChecks INTEGER NOT NULL DEFAULT 0,
                    Seller TEXT NOT NULL,
                    Buyer TEXT NOT NULL,
                    LineItems TEXT NOT NULL,
                    RawExtractedFieldsJson TEXT DEFAULT '{}',
                    DetectedIssuesJson TEXT NOT NULL DEFAULT '[]',
                    SuggestedCorrectionsJson TEXT NOT NULL DEFAULT '[]',
                    AuditRecordsJson TEXT DEFAULT '[]',
                    SubmittedAt TEXT,
                    CreatedByUserId TEXT NOT NULL DEFAULT '',
                    CreatedByUserName TEXT NOT NULL DEFAULT '',
                    CreatedByRole TEXT NOT NULL DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS FaqItems (
                    Id TEXT PRIMARY KEY,
                    Category TEXT NOT NULL,
                    Question TEXT NOT NULL,
                    Answer TEXT NOT NULL,
                    SortOrder INTEGER NOT NULL DEFAULT 0
                );
            ";
            userCmd.ExecuteNonQuery();

            RunUsersSchemaMigrations(userConn);
        }

        // 2. Initialize Separate Admin Database (1 Admin Credential + Master Oversight Archive Reports)
        using (var adminConn = new SqliteConnection(AdminConnectionString))
        {
            adminConn.Open();
            using var adminCmd = adminConn.CreateCommand();
            adminCmd.CommandText = @"
                PRAGMA journal_mode = WAL;
                PRAGMA foreign_keys = ON;

                CREATE TABLE IF NOT EXISTS AdminAccounts (
                    Id TEXT PRIMARY KEY,
                    Email TEXT UNIQUE NOT NULL,
                    PasswordHash TEXT NOT NULL,
                    Salt TEXT NOT NULL,
                    FullName TEXT NOT NULL,
                    Role TEXT NOT NULL,
                    JobTitle TEXT NOT NULL,
                    PhoneNumber TEXT NOT NULL DEFAULT '',
                    PreferredLanguage TEXT NOT NULL DEFAULT 'English (United States)',
                    TimeZone TEXT NOT NULL DEFAULT '(GMT+00:00) London',
                    CreatedAt TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS AdminReports (
                    ReportId TEXT PRIMARY KEY,
                    ShipmentId TEXT NOT NULL,
                    InvoiceName TEXT NOT NULL,
                    GeneratedDateTime TEXT NOT NULL,
                    Route TEXT NOT NULL,
                    Status TEXT NOT NULL,
                    IssuesCount INTEGER NOT NULL,
                    ReadinessScore INTEGER NOT NULL,
                    CriticalIssues INTEGER NOT NULL DEFAULT 0,
                    Warnings INTEGER NOT NULL DEFAULT 0,
                    PassedChecks INTEGER NOT NULL DEFAULT 0,
                    Seller TEXT NOT NULL,
                    Buyer TEXT NOT NULL,
                    LineItems TEXT NOT NULL,
                    RawExtractedFieldsJson TEXT DEFAULT '{}',
                    DetectedIssuesJson TEXT NOT NULL DEFAULT '[]',
                    SuggestedCorrectionsJson TEXT NOT NULL DEFAULT '[]',
                    AuditRecordsJson TEXT DEFAULT '[]',
                    SubmittedAt TEXT,
                    CreatedByUserId TEXT NOT NULL DEFAULT '',
                    CreatedByUserName TEXT NOT NULL DEFAULT '',
                    CreatedByRole TEXT NOT NULL DEFAULT '',
                    IsDeletedByUser INTEGER NOT NULL DEFAULT 0,
                    UserLifecycleStatus TEXT NOT NULL DEFAULT 'Active',
                    DeletedByUserAt TEXT
                );
            ";
            adminCmd.ExecuteNonQuery();
            RunAdminSchemaMigrations(adminConn);
        }

        // 3. Migrate existing data from legacy crossborder.db if present and target DBs are empty
        MigrateFromLegacySingleDbIfNeeded();

        // 4. Seed separated credentials, shipper profiles, and FAQs
        using (var userConn = new SqliteConnection(UsersConnectionString))
        {
            userConn.Open();
            SeedNonAdminUsers(userConn);
            SeedShipperProfile(userConn);
            SeedFaqs(userConn);
        }

        using (var adminConn = new SqliteConnection(AdminConnectionString))
        {
            adminConn.Open();
            SeedAdminAccount(adminConn);
        }
    }

    private static void RunUsersSchemaMigrations(SqliteConnection connection)
    {
        var userCols = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        using (var uColCmd = connection.CreateCommand())
        {
            uColCmd.CommandText = "PRAGMA table_info(Users);";
            using var r = uColCmd.ExecuteReader();
            while (r.Read()) userCols.Add(r.GetString(1));
        }
        var userExtraCols = new (string Name, string DefaultVal)[]
        {
            ("PhoneNumber", "''"),
            ("PreferredLanguage", "'English (United States)'"),
            ("TimeZone", "'(GMT+00:00) London'")
        };
        foreach (var (colName, defVal) in userExtraCols)
        {
            if (!userCols.Contains(colName))
            {
                using var addCmd = connection.CreateCommand();
                addCmd.CommandText = $"ALTER TABLE Users ADD COLUMN {colName} TEXT NOT NULL DEFAULT {defVal};";
                addCmd.ExecuteNonQuery();
            }
        }

        // Remove admin account from Users table if it ever existed in Users DB
        using (var delAdmin = connection.CreateCommand())
        {
            delAdmin.CommandText = "DELETE FROM Users WHERE Id = 'user-2' OR LOWER(Email) = 'admin@crossborder.io';";
            delAdmin.ExecuteNonQuery();
        }
    }

    private static void RunAdminSchemaMigrations(SqliteConnection connection)
    {
        var adminCols = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        using (var aColCmd = connection.CreateCommand())
        {
            aColCmd.CommandText = "PRAGMA table_info(AdminReports);";
            using var r = aColCmd.ExecuteReader();
            while (r.Read()) adminCols.Add(r.GetString(1));
        }
        if (!adminCols.Contains("IsDeletedByUser"))
        {
            using var addCmd = connection.CreateCommand();
            addCmd.CommandText = "ALTER TABLE AdminReports ADD COLUMN IsDeletedByUser INTEGER NOT NULL DEFAULT 0;";
            addCmd.ExecuteNonQuery();
        }
        if (!adminCols.Contains("UserLifecycleStatus"))
        {
            using var addCmd = connection.CreateCommand();
            addCmd.CommandText = "ALTER TABLE AdminReports ADD COLUMN UserLifecycleStatus TEXT NOT NULL DEFAULT 'Active';";
            addCmd.ExecuteNonQuery();
        }
        if (!adminCols.Contains("DeletedByUserAt"))
        {
            using var addCmd = connection.CreateCommand();
            addCmd.CommandText = "ALTER TABLE AdminReports ADD COLUMN DeletedByUserAt TEXT;";
            addCmd.ExecuteNonQuery();
        }
    }

    private static void MigrateFromLegacySingleDbIfNeeded()
    {
        if (!File.Exists(LegacyDbPath)) return;

        try
        {
            using var legacyConn = new SqliteConnection($"Data Source={LegacyDbPath}");
            legacyConn.Open();

            // Check if legacy Users table exists
            using var tblCmd = legacyConn.CreateCommand();
            tblCmd.CommandText = "SELECT name FROM sqlite_master WHERE type='table' AND name='Users';";
            if (tblCmd.ExecuteScalar() == null) return;

            // 1. Copy user-1 and user-3 into crossborder_users.db if Users is empty
            using (var userConn = new SqliteConnection(UsersConnectionString))
            {
                userConn.Open();
                using var cntCmd = userConn.CreateCommand();
                cntCmd.CommandText = "SELECT COUNT(*) FROM Users;";
                if (Convert.ToInt32(cntCmd.ExecuteScalar() ?? 0) == 0)
                {
                    using var selUsers = legacyConn.CreateCommand();
                    selUsers.CommandText = "SELECT Id, Email, PasswordHash, Salt, FullName, Role, JobTitle, CreatedAt FROM Users WHERE Id IN ('user-1', 'user-3');";
                    using var ur = selUsers.ExecuteReader();
                    while (ur.Read())
                    {
                        using var ins = userConn.CreateCommand();
                        ins.CommandText = @"
                            INSERT OR IGNORE INTO Users (Id, Email, PasswordHash, Salt, FullName, Role, JobTitle, CreatedAt)
                            VALUES (@Id, @Email, @Hash, @Salt, @FullName, @Role, @JobTitle, @CreatedAt);";
                        ins.Parameters.AddWithValue("@Id", ur.GetString(0));
                        ins.Parameters.AddWithValue("@Email", ur.GetString(1));
                        ins.Parameters.AddWithValue("@Hash", ur.GetString(2));
                        ins.Parameters.AddWithValue("@Salt", ur.GetString(3));
                        ins.Parameters.AddWithValue("@FullName", ur.GetString(4));
                        ins.Parameters.AddWithValue("@Role", ur.GetString(5));
                        ins.Parameters.AddWithValue("@JobTitle", ur.GetString(6));
                        ins.Parameters.AddWithValue("@CreatedAt", ur.GetString(7));
                        ins.ExecuteNonQuery();
                    }
                }

                // Copy existing ValidationReports to UserReports if empty
                using var rCntCmd = userConn.CreateCommand();
                rCntCmd.CommandText = "SELECT COUNT(*) FROM ValidationReports;";
                using var adminConn = new SqliteConnection(AdminConnectionString);
                adminConn.Open();
                using var arCntCmd = adminConn.CreateCommand();
                arCntCmd.CommandText = "SELECT COUNT(*) FROM AdminReports;";

                if (Convert.ToInt32(rCntCmd.ExecuteScalar() ?? 0) == 0 && Convert.ToInt32(arCntCmd.ExecuteScalar() ?? 0) == 0)
                {
                    using var legacyRptTbl = legacyConn.CreateCommand();
                    legacyRptTbl.CommandText = "SELECT name FROM sqlite_master WHERE type='table' AND name='ValidationReports';";
                    if (legacyRptTbl.ExecuteScalar() != null)
                    {
                        var lCols = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
                        using (var lc = legacyConn.CreateCommand())
                        {
                            lc.CommandText = "PRAGMA table_info(ValidationReports);";
                            using var lr = lc.ExecuteReader();
                            while (lr.Read()) lCols.Add(lr.GetString(1));
                        }
                        bool hasOwnershipCols = lCols.Contains("CreatedByUserId") && lCols.Contains("CreatedByUserName") && lCols.Contains("CreatedByRole");

                        using var selRep = legacyConn.CreateCommand();
                        selRep.CommandText = hasOwnershipCols
                            ? "SELECT ReportId, ShipmentId, InvoiceName, GeneratedDateTime, Route, Status, IssuesCount, ReadinessScore, CriticalIssues, Warnings, PassedChecks, Seller, Buyer, LineItems, DetectedIssuesJson, SuggestedCorrectionsJson, AuditRecordsJson, SubmittedAt, CreatedByUserId, CreatedByUserName, CreatedByRole FROM ValidationReports;"
                            : "SELECT ReportId, ShipmentId, InvoiceName, GeneratedDateTime, Route, Status, IssuesCount, ReadinessScore, CriticalIssues, Warnings, PassedChecks, Seller, Buyer, LineItems, DetectedIssuesJson, SuggestedCorrectionsJson, AuditRecordsJson, SubmittedAt FROM ValidationReports;";

                        using var rr = selRep.ExecuteReader();
                        while (rr.Read())
                        {
                            string rId = rr.GetString(0);
                            string cUid = hasOwnershipCols && !rr.IsDBNull(18) ? rr.GetString(18) : "";
                            string cUname = hasOwnershipCols && !rr.IsDBNull(19) ? rr.GetString(19) : "";
                            string cRole = hasOwnershipCols && !rr.IsDBNull(20) ? rr.GetString(20) : "";

                            using var insU = userConn.CreateCommand();
                            insU.CommandText = @"
                                INSERT OR IGNORE INTO ValidationReports (
                                    ReportId, ShipmentId, InvoiceName, GeneratedDateTime, Route, Status, IssuesCount,
                                    ReadinessScore, CriticalIssues, Warnings, PassedChecks, Seller, Buyer, LineItems,
                                    DetectedIssuesJson, SuggestedCorrectionsJson, AuditRecordsJson, SubmittedAt,
                                    CreatedByUserId, CreatedByUserName, CreatedByRole
                                ) VALUES (
                                    @ReportId, @ShipmentId, @InvoiceName, @GeneratedDateTime, @Route, @Status, @IssuesCount,
                                    @ReadinessScore, @CriticalIssues, @Warnings, @PassedChecks, @Seller, @Buyer, @LineItems,
                                    @DetectedIssuesJson, @SuggestedCorrectionsJson, @AuditRecordsJson, @SubmittedAt,
                                    @CreatedByUserId, @CreatedByUserName, @CreatedByRole
                                );";
                            insU.Parameters.AddWithValue("@ReportId", rId);
                            insU.Parameters.AddWithValue("@ShipmentId", rr.GetString(1));
                            insU.Parameters.AddWithValue("@InvoiceName", rr.GetString(2));
                            insU.Parameters.AddWithValue("@GeneratedDateTime", rr.GetString(3));
                            insU.Parameters.AddWithValue("@Route", rr.GetString(4));
                            insU.Parameters.AddWithValue("@Status", rr.GetString(5));
                            insU.Parameters.AddWithValue("@IssuesCount", rr.GetInt32(6));
                            insU.Parameters.AddWithValue("@ReadinessScore", rr.GetInt32(7));
                            insU.Parameters.AddWithValue("@CriticalIssues", rr.GetInt32(8));
                            insU.Parameters.AddWithValue("@Warnings", rr.GetInt32(9));
                            insU.Parameters.AddWithValue("@PassedChecks", rr.GetInt32(10));
                            insU.Parameters.AddWithValue("@Seller", rr.GetString(11));
                            insU.Parameters.AddWithValue("@Buyer", rr.GetString(12));
                            insU.Parameters.AddWithValue("@LineItems", rr.GetString(13));
                            insU.Parameters.AddWithValue("@DetectedIssuesJson", rr.IsDBNull(14) ? "[]" : rr.GetString(14));
                            insU.Parameters.AddWithValue("@SuggestedCorrectionsJson", rr.IsDBNull(15) ? "[]" : rr.GetString(15));
                            insU.Parameters.AddWithValue("@AuditRecordsJson", rr.IsDBNull(16) ? "[]" : rr.GetString(16));
                            insU.Parameters.AddWithValue("@SubmittedAt", rr.IsDBNull(17) ? DBNull.Value : rr.GetString(17));
                            insU.Parameters.AddWithValue("@CreatedByUserId", cUid);
                            insU.Parameters.AddWithValue("@CreatedByUserName", cUname);
                            insU.Parameters.AddWithValue("@CreatedByRole", cRole);
                            insU.ExecuteNonQuery();

                            using var insA = adminConn.CreateCommand();
                            insA.CommandText = @"
                                INSERT OR IGNORE INTO AdminReports (
                                    ReportId, ShipmentId, InvoiceName, GeneratedDateTime, Route, Status, IssuesCount,
                                    ReadinessScore, CriticalIssues, Warnings, PassedChecks, Seller, Buyer, LineItems,
                                    DetectedIssuesJson, SuggestedCorrectionsJson, AuditRecordsJson, SubmittedAt,
                                    CreatedByUserId, CreatedByUserName, CreatedByRole, IsDeletedByUser, UserLifecycleStatus
                                ) VALUES (
                                    @ReportId, @ShipmentId, @InvoiceName, @GeneratedDateTime, @Route, @Status, @IssuesCount,
                                    @ReadinessScore, @CriticalIssues, @Warnings, @PassedChecks, @Seller, @Buyer, @LineItems,
                                    @DetectedIssuesJson, @SuggestedCorrectionsJson, @AuditRecordsJson, @SubmittedAt,
                                    @CreatedByUserId, @CreatedByUserName, @CreatedByRole, 0, 'Active'
                                );";
                            foreach (SqliteParameter p in insU.Parameters)
                            {
                                insA.Parameters.AddWithValue(p.ParameterName, p.Value ?? DBNull.Value);
                            }
                            insA.ExecuteNonQuery();
                        }
                    }
                }
            }

            // 2. Copy user-2 into crossborder_admin.db if AdminAccounts is empty
            using (var adminConn = new SqliteConnection(AdminConnectionString))
            {
                adminConn.Open();
                using var cntCmd = adminConn.CreateCommand();
                cntCmd.CommandText = "SELECT COUNT(*) FROM AdminAccounts;";
                if (Convert.ToInt32(cntCmd.ExecuteScalar() ?? 0) == 0)
                {
                    using var selAdmin = legacyConn.CreateCommand();
                    selAdmin.CommandText = "SELECT Id, Email, PasswordHash, Salt, FullName, Role, JobTitle, CreatedAt FROM Users WHERE Id = 'user-2' LIMIT 1;";
                    using var ar = selAdmin.ExecuteReader();
                    if (ar.Read())
                    {
                        using var ins = adminConn.CreateCommand();
                        ins.CommandText = @"
                            INSERT OR IGNORE INTO AdminAccounts (Id, Email, PasswordHash, Salt, FullName, Role, JobTitle, CreatedAt)
                            VALUES (@Id, @Email, @Hash, @Salt, @FullName, @Role, @JobTitle, @CreatedAt);";
                        ins.Parameters.AddWithValue("@Id", ar.GetString(0));
                        ins.Parameters.AddWithValue("@Email", ar.GetString(1));
                        ins.Parameters.AddWithValue("@Hash", ar.GetString(2));
                        ins.Parameters.AddWithValue("@Salt", ar.GetString(3));
                        ins.Parameters.AddWithValue("@FullName", ar.GetString(4));
                        ins.Parameters.AddWithValue("@Role", ar.GetString(5));
                        ins.Parameters.AddWithValue("@JobTitle", ar.GetString(6));
                        ins.Parameters.AddWithValue("@CreatedAt", ar.GetString(7));
                        ins.ExecuteNonQuery();
                    }
                }
            }
        }
        catch
        {
            // Legacy migration is best-effort
        }
    }

    public static DbStatusResult TestConnection()
    {
        try
        {
            using var userConn = new SqliteConnection(UsersConnectionString);
            userConn.Open();
            using var adminConn = new SqliteConnection(AdminConnectionString);
            adminConn.Open();

            var tables = new List<string>();
            using (var cmd = userConn.CreateCommand())
            {
                cmd.CommandText = "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%';";
                using var reader = cmd.ExecuteReader();
                while (reader.Read()) tables.Add($"users:{reader.GetString(0)}");
            }
            using (var cmd = adminConn.CreateCommand())
            {
                cmd.CommandText = "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%';";
                using var reader = cmd.ExecuteReader();
                while (reader.Read()) tables.Add($"admin:{reader.GetString(0)}");
            }

            using var userCountCmd = userConn.CreateCommand();
            userCountCmd.CommandText = "SELECT COUNT(*) FROM Users;";
            var userCount = Convert.ToInt32(userCountCmd.ExecuteScalar() ?? 0);

            using var adminCountCmd = adminConn.CreateCommand();
            adminCountCmd.CommandText = "SELECT COUNT(*) FROM AdminAccounts;";
            var adminCount = Convert.ToInt32(adminCountCmd.ExecuteScalar() ?? 0);

            using var reportCountCmd = adminConn.CreateCommand();
            reportCountCmd.CommandText = "SELECT COUNT(*) FROM AdminReports;";
            var reportsCount = Convert.ToInt32(reportCountCmd.ExecuteScalar() ?? 0);

            return new DbStatusResult(
                true,
                $"UsersDB={ResolvedUsersDbPath} | AdminDB={ResolvedAdminDbPath}",
                userCount + adminCount,
                reportsCount,
                tables,
                null
            );
        }
        catch (Exception ex)
        {
            return new DbStatusResult(false, ResolvedUsersDbPath, 0, 0, new List<string>(), ex.Message);
        }
    }

    private static void SeedNonAdminUsers(SqliteConnection connection)
    {
        // Strictly 2 non-admin operational credentials stored in crossborder_users.db
        var usersToSeed = new[]
        {
            ("user-1", "user@customs-ready.com", "User@2026!", "Customs Shipper Lead", "Logistics Manager", "Shipper & Logistics Lead"),
            ("user-3", "broker@crossborder.io", "Broker@2026!", "Licensed Customs Broker", "Brokerage Operations", "Authorized Customs Broker")
        };

        foreach (var (id, email, password, fullName, role, jobTitle) in usersToSeed)
        {
            using var checkCmd = connection.CreateCommand();
            checkCmd.CommandText = "SELECT Email FROM Users WHERE Id = @Id LIMIT 1;";
            checkCmd.Parameters.AddWithValue("@Id", id);
            var existingEmail = checkCmd.ExecuteScalar() as string;

            bool needsSeedOrSync = string.IsNullOrEmpty(existingEmail) ||
                !existingEmail.Equals(email, StringComparison.OrdinalIgnoreCase);

            if (needsSeedOrSync)
            {
                var (hash, salt) = HashPassword(password);
                using var insertCmd = connection.CreateCommand();
                insertCmd.CommandText = @"
                    INSERT OR REPLACE INTO Users (Id, Email, PasswordHash, Salt, FullName, Role, JobTitle, CreatedAt)
                    VALUES (@Id, @Email, @Hash, @Salt, @FullName, @Role, @JobTitle, @CreatedAt);
                ";
                insertCmd.Parameters.AddWithValue("@Id", id);
                insertCmd.Parameters.AddWithValue("@Email", email);
                insertCmd.Parameters.AddWithValue("@Hash", hash);
                insertCmd.Parameters.AddWithValue("@Salt", salt);
                insertCmd.Parameters.AddWithValue("@FullName", fullName);
                insertCmd.Parameters.AddWithValue("@Role", role);
                insertCmd.Parameters.AddWithValue("@JobTitle", jobTitle);
                insertCmd.Parameters.AddWithValue("@CreatedAt", DateTime.UtcNow.ToString("o"));
                insertCmd.ExecuteNonQuery();
            }
        }
    }

    private static void SeedAdminAccount(SqliteConnection adminConnection)
    {
        // Strictly 1 Admin Officer credential stored in separate crossborder_admin.db
        const string id = "user-2";
        const string email = "admin@crossborder.io";
        const string password = "Admin@Customs2026!";
        const string fullName = "Admin Officer";
        const string role = "Global Customs Admin";
        const string jobTitle = "Compliance Administrator";

        using var checkCmd = adminConnection.CreateCommand();
        checkCmd.CommandText = "SELECT Email FROM AdminAccounts WHERE Id = @Id LIMIT 1;";
        checkCmd.Parameters.AddWithValue("@Id", id);
        var existingEmail = checkCmd.ExecuteScalar() as string;

        bool needsSeedOrSync = string.IsNullOrEmpty(existingEmail) ||
            !existingEmail.Equals(email, StringComparison.OrdinalIgnoreCase);

        if (needsSeedOrSync)
        {
            var (hash, salt) = HashPassword(password);
            using var insertCmd = adminConnection.CreateCommand();
            insertCmd.CommandText = @"
                INSERT OR REPLACE INTO AdminAccounts (Id, Email, PasswordHash, Salt, FullName, Role, JobTitle, CreatedAt)
                VALUES (@Id, @Email, @Hash, @Salt, @FullName, @Role, @JobTitle, @CreatedAt);
            ";
            insertCmd.Parameters.AddWithValue("@Id", id);
            insertCmd.Parameters.AddWithValue("@Email", email);
            insertCmd.Parameters.AddWithValue("@Hash", hash);
            insertCmd.Parameters.AddWithValue("@Salt", salt);
            insertCmd.Parameters.AddWithValue("@FullName", fullName);
            insertCmd.Parameters.AddWithValue("@Role", role);
            insertCmd.Parameters.AddWithValue("@JobTitle", jobTitle);
            insertCmd.Parameters.AddWithValue("@CreatedAt", DateTime.UtcNow.ToString("o"));
            insertCmd.ExecuteNonQuery();
        }
    }

    private static void SeedShipperProfile(SqliteConnection connection)
    {
        // Admin-verified, read-only Company & Shipper Profiles for Customs Shipper Lead (user-1) and Licensed Customs Broker (user-3).
        // Admin Officer (user-2) intentionally does NOT have a Company & Shipper profile.
        var profiles = new[]
        {
            (
                Id: "profile-user-1",
                UserId: "user-1",
                CompanyName: "Apex Global Exports Pvt. Ltd.",
                BrokerAccountNumber: "CB-SHIP-88412",
                CompanyAddress: "Plot 42, Guindy Industrial Estate, Chennai 600032",
                Country: "India",
                EoriNumber: "IN948271004000",
                Ein: "84-2910482",
                IecGstNumber: "33AABCA8921F1Z4",
                DefaultShipperName: "Customs Shipper Lead · Apex Global Exports",
                DefaultShipperContact: "user@customs-ready.com",
                DefaultCurrency: "INR — Indian Rupee",
                DefaultIncoterms: "FOB — Free on Board",
                DefaultCountryOfOrigin: "India"
            ),
            (
                Id: "profile-user-3",
                UserId: "user-3",
                CompanyName: "Meridian Brokerage & Customs Associates",
                BrokerAccountNumber: "LCB-BRK-55290",
                CompanyAddress: "Suite 410, Harbor Trade Center, Newark, NJ 07114",
                Country: "United States",
                EoriNumber: "US552904182000",
                Ein: "47-8192034",
                IecGstNumber: "BRK-US-99210-LCB",
                DefaultShipperName: "Licensed Customs Broker · Meridian Associates",
                DefaultShipperContact: "broker@crossborder.io",
                DefaultCurrency: "USD — US Dollar",
                DefaultIncoterms: "DDP — Delivered Duty Paid",
                DefaultCountryOfOrigin: "United States"
            )
        };

        foreach (var p in profiles)
        {
            using var checkCmd = connection.CreateCommand();
            checkCmd.CommandText = "SELECT COUNT(*) FROM ShipperProfiles WHERE UserId = @UserId;";
            checkCmd.Parameters.AddWithValue("@UserId", p.UserId);
            var exists = (long)(checkCmd.ExecuteScalar() ?? 0) > 0;
            if (!exists)
            {
                using var insertCmd = connection.CreateCommand();
                insertCmd.CommandText = @"
                    INSERT OR REPLACE INTO ShipperProfiles (
                        Id, UserId, CompanyName, BrokerAccountNumber, CompanyAddress, Country,
                        EoriNumber, Ein, IecGstNumber, DefaultShipperName, DefaultShipperContact,
                        DefaultCurrency, DefaultIncoterms, DefaultCountryOfOrigin
                    ) VALUES (
                        @Id, @UserId, @CompanyName, @BrokerAccountNumber, @CompanyAddress, @Country,
                        @EoriNumber, @Ein, @IecGstNumber, @DefaultShipperName, @DefaultShipperContact,
                        @DefaultCurrency, @DefaultIncoterms, @DefaultCountryOfOrigin
                    );
                ";
                insertCmd.Parameters.AddWithValue("@Id", p.Id);
                insertCmd.Parameters.AddWithValue("@UserId", p.UserId);
                insertCmd.Parameters.AddWithValue("@CompanyName", p.CompanyName);
                insertCmd.Parameters.AddWithValue("@BrokerAccountNumber", p.BrokerAccountNumber);
                insertCmd.Parameters.AddWithValue("@CompanyAddress", p.CompanyAddress);
                insertCmd.Parameters.AddWithValue("@Country", p.Country);
                insertCmd.Parameters.AddWithValue("@EoriNumber", p.EoriNumber);
                insertCmd.Parameters.AddWithValue("@Ein", p.Ein);
                insertCmd.Parameters.AddWithValue("@IecGstNumber", p.IecGstNumber);
                insertCmd.Parameters.AddWithValue("@DefaultShipperName", p.DefaultShipperName);
                insertCmd.Parameters.AddWithValue("@DefaultShipperContact", p.DefaultShipperContact);
                insertCmd.Parameters.AddWithValue("@DefaultCurrency", p.DefaultCurrency);
                insertCmd.Parameters.AddWithValue("@DefaultIncoterms", p.DefaultIncoterms);
                insertCmd.Parameters.AddWithValue("@DefaultCountryOfOrigin", p.DefaultCountryOfOrigin);
                insertCmd.ExecuteNonQuery();
            }
        }
    }

    private static void SeedFaqs(SqliteConnection connection)
    {
        var faqs = new[]
        {
            ("faq-1", "Getting Started", "How do I get started with CrossBorder Ready?", "Upload your commercial invoice in any format (photos, scans, PDF, CSV, Excel, or text files). The AI extracts all particulars and checks customs compliance.", 1),
            ("faq-2", "Document Uploads", "Which file formats are supported?", "We support all unstructured formats: smartphone photos, handwritten chits, scanned PDFs, Excel (.xlsx/.csv), and plain text manifests without any fixed templates.", 2),
            ("faq-3", "AI Validation", "How does AI validation work?", "PaddleOCR extracts every visible line item and entity, then Qwen AI verifies Seller/Buyer details, declared amounts and native currencies, item quantities, and optional locations.", 3),
            ("faq-4", "Customs Documentation", "Why are some invoice fields shown as warnings?", "Missing optional details such as Seller, Buyer, or Source & Destination are logged as non-blocking advisory warnings (-6 pts each). You can fix them in Step 3 or submit directly with them documented in the report.", 4),
            ("faq-5", "Reports & Submission", "When are reports saved?", "Reports start at 0. Only upon completing Review & Fix and clicking 'Submit for Customs Clearance' is an official clearance certificate recorded in the SQLite database.", 5)
        };

        foreach (var (id, cat, q, a, order) in faqs)
        {
            using var checkCmd = connection.CreateCommand();
            checkCmd.CommandText = "SELECT Answer FROM FaqItems WHERE Id = @Id";
            checkCmd.Parameters.AddWithValue("@Id", id);
            var existingAns = checkCmd.ExecuteScalar() as string;

            if (existingAns == null)
            {
                using var ins = connection.CreateCommand();
                ins.CommandText = @"
                    INSERT INTO FaqItems (Id, Category, Question, Answer, SortOrder)
                    VALUES (@Id, @Cat, @Q, @A, @Order);
                ";
                ins.Parameters.AddWithValue("@Id", id);
                ins.Parameters.AddWithValue("@Cat", cat);
                ins.Parameters.AddWithValue("@Q", q);
                ins.Parameters.AddWithValue("@A", a);
                ins.Parameters.AddWithValue("@Order", order);
                ins.ExecuteNonQuery();
            }
            else if (id is "faq-3" or "faq-4" && existingAns.Contains("Harmonized", StringComparison.OrdinalIgnoreCase))
            {
                using var upd = connection.CreateCommand();
                upd.CommandText = "UPDATE FaqItems SET Question = @Q, Answer = @A WHERE Id = @Id;";
                upd.Parameters.AddWithValue("@Id", id);
                upd.Parameters.AddWithValue("@Q", q);
                upd.Parameters.AddWithValue("@A", a);
                upd.ExecuteNonQuery();
            }
        }
    }

    public static (string Hash, string Salt) HashPassword(string password)
    {
        byte[] saltBytes = RandomNumberGenerator.GetBytes(16);
        string salt = Convert.ToBase64String(saltBytes);

        byte[] hashBytes = Rfc2898DeriveBytes.Pbkdf2(
            Encoding.UTF8.GetBytes(password),
            saltBytes,
            iterations: 100_000,
            HashAlgorithmName.SHA256,
            outputLength: 32);

        return (Convert.ToBase64String(hashBytes), salt);
    }

    public static bool VerifyPassword(string password, string storedHash, string storedSalt)
    {
        byte[] saltBytes = Convert.FromBase64String(storedSalt);
        byte[] hashBytes = Rfc2898DeriveBytes.Pbkdf2(
            Encoding.UTF8.GetBytes(password),
            saltBytes,
            iterations: 100_000,
            HashAlgorithmName.SHA256,
            outputLength: 32);

        return CryptographicOperations.FixedTimeEquals(hashBytes, Convert.FromBase64String(storedHash));
    }
}
