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
    private static readonly string ResolvedDbPath = ResolveDbPath();
    public static string DbPath => ResolvedDbPath;
    public static string ConnectionString => $"Data Source={ResolvedDbPath}";

    private static string ResolveDbPath()
    {
        // 1. Explicit environment variable if specified
        var envPath = Environment.GetEnvironmentVariable("CROSSBORDER_DB_PATH");
        if (!string.IsNullOrWhiteSpace(envPath)) return envPath;

        // 2. Check if running inside project source directory (backend/CrossBorderReady.Api)
        var currentDir = Directory.GetCurrentDirectory();
        if (File.Exists(Path.Combine(currentDir, "CrossBorderReady.Api.csproj")))
        {
            var projectData = Path.Combine(currentDir, "Data");
            if (!Directory.Exists(projectData)) Directory.CreateDirectory(projectData);
            return Path.Combine(projectData, "crossborder.db");
        }

        // 3. If running from repository root (d:\AI-Powered-Customs-Documentation-Analyzer-and-Generator)
        var rootBackendData = Path.Combine(currentDir, "backend", "CrossBorderReady.Api", "Data");
        if (Directory.Exists(Path.Combine(currentDir, "backend", "CrossBorderReady.Api")))
        {
            if (!Directory.Exists(rootBackendData)) Directory.CreateDirectory(rootBackendData);
            return Path.Combine(rootBackendData, "crossborder.db");
        }

        // 4. If running from bin/Debug/net10.0, step up to project source Data folder
        try
        {
            var stepUp = Path.GetFullPath(Path.Combine(AppContext.BaseDirectory, "..", "..", "..", "Data"));
            var stepUpProject = Path.GetFullPath(Path.Combine(AppContext.BaseDirectory, "..", "..", ".."));
            if (File.Exists(Path.Combine(stepUpProject, "CrossBorderReady.Api.csproj")))
            {
                if (!Directory.Exists(stepUp)) Directory.CreateDirectory(stepUp);
                return Path.Combine(stepUp, "crossborder.db");
            }
        }
        catch
        {
            // Ignore path resolution error and fall back
        }

        // 5. Stable Fallback: AppContext BaseDirectory Data folder
        var baseDataDir = Path.Combine(AppContext.BaseDirectory, "Data");
        if (!Directory.Exists(baseDataDir)) Directory.CreateDirectory(baseDataDir);
        return Path.Combine(baseDataDir, "crossborder.db");
    }

    public static void Initialize()
    {
        var dir = Path.GetDirectoryName(ResolvedDbPath);
        if (!string.IsNullOrEmpty(dir) && !Directory.Exists(dir))
        {
            Directory.CreateDirectory(dir);
        }

        using var connection = new SqliteConnection(ConnectionString);
        connection.Open();

        using var command = connection.CreateCommand();
        command.CommandText = @"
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
                CreatedAt TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS ShipperProfiles (
                Id TEXT PRIMARY KEY,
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
                SubmittedAt TEXT
            );

            CREATE TABLE IF NOT EXISTS FaqItems (
                Id TEXT PRIMARY KEY,
                Category TEXT NOT NULL,
                Question TEXT NOT NULL,
                Answer TEXT NOT NULL,
                SortOrder INTEGER NOT NULL DEFAULT 0
            );
        ";
        command.ExecuteNonQuery();

        RunSchemaMigrations(connection);
        SeedUsers(connection);
        SeedShipperProfile(connection);
        SeedFaqs(connection);
    }

    private static void RunSchemaMigrations(SqliteConnection connection)
    {
        // Rename legacy UpsAccountNumber column if present
        var shipperCols = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        using (var colCmd = connection.CreateCommand())
        {
            colCmd.CommandText = "PRAGMA table_info(ShipperProfiles);";
            using var r = colCmd.ExecuteReader();
            while (r.Read()) shipperCols.Add(r.GetString(1));
        }
        if (shipperCols.Contains("UpsAccountNumber") && !shipperCols.Contains("BrokerAccountNumber"))
        {
            using var alt = connection.CreateCommand();
            alt.CommandText = "ALTER TABLE ShipperProfiles RENAME COLUMN UpsAccountNumber TO BrokerAccountNumber;";
            alt.ExecuteNonQuery();
        }

        // Add breakdown count columns to ValidationReports if upgrading existing DB
        var reportCols = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        using (var rColCmd = connection.CreateCommand())
        {
            rColCmd.CommandText = "PRAGMA table_info(ValidationReports);";
            using var r = rColCmd.ExecuteReader();
            while (r.Read()) reportCols.Add(r.GetString(1));
        }
        foreach (var col in new[] { "CriticalIssues", "Warnings", "PassedChecks" })
        {
            if (!reportCols.Contains(col))
            {
                using var addCmd = connection.CreateCommand();
                addCmd.CommandText = $"ALTER TABLE ValidationReports ADD COLUMN {col} INTEGER NOT NULL DEFAULT 0;";
                addCmd.ExecuteNonQuery();
            }
        }

        // Migrate legacy user emails if still present
        using (var uMig = connection.CreateCommand())
        {
            uMig.CommandText = @"
                UPDATE Users SET Email = 'admin@crossborder.io' WHERE LOWER(Email) = 'admin@ups.com';
                UPDATE Users SET Email = 'broker@crossborder.io' WHERE LOWER(Email) = 'broker@ups.com';
            ";
            uMig.ExecuteNonQuery();
        }

        // Migrate non-sequential legacy ReportIds (e.g., RPT-1347, RPT-0412) into unique RPT-1..N
        var existingRows = new List<(string RowId, string ReportId, string? SubRef)>();
        using (var rSel = connection.CreateCommand())
        {
            rSel.CommandText = "SELECT rowid, ReportId, SubmittedAt FROM ValidationReports ORDER BY GeneratedDateTime ASC, rowid ASC;";
            using var r = rSel.ExecuteReader();
            while (r.Read())
            {
                existingRows.Add((r.GetInt64(0).ToString(), r.GetString(1), r.IsDBNull(2) ? null : r.GetString(2)));
            }
        }

        bool needsRenumber = existingRows.Any(x =>
        {
            var m = System.Text.RegularExpressions.Regex.Match(x.ReportId, @"^RPT-(\d+)$");
            return !m.Success || !int.TryParse(m.Groups[1].Value, out int n) || n > Math.Max(existingRows.Count + 50, 50);
        });

        if (needsRenumber && existingRows.Count > 0)
        {
            int seq = 1;
            foreach (var (rowId, _, subRef) in existingRows)
            {
                string newId = $"RPT-{seq++}";
                string? cleanSub = subRef != null ? subRef.Replace("UPS-CB-", "CB-") : null;
                using var upd = connection.CreateCommand();
                upd.CommandText = "UPDATE ValidationReports SET ReportId = @NewId, SubmittedAt = @SubRef WHERE rowid = @RowId;";
                upd.Parameters.AddWithValue("@NewId", newId);
                upd.Parameters.AddWithValue("@SubRef", (object?)cleanSub ?? DBNull.Value);
                upd.Parameters.AddWithValue("@RowId", long.Parse(rowId));
                upd.ExecuteNonQuery();
            }
        }
    }

    public static DbStatusResult TestConnection()
    {
        try
        {
            using var connection = new SqliteConnection(ConnectionString);
            connection.Open();

            using var cmd = connection.CreateCommand();
            cmd.CommandText = "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%';";
            var tables = new List<string>();
            using (var reader = cmd.ExecuteReader())
            {
                while (reader.Read())
                {
                    tables.Add(reader.GetString(0));
                }
            }

            using var userCountCmd = connection.CreateCommand();
            userCountCmd.CommandText = "SELECT COUNT(*) FROM Users;";
            var userCount = Convert.ToInt32(userCountCmd.ExecuteScalar() ?? 0);

            using var reportCountCmd = connection.CreateCommand();
            reportCountCmd.CommandText = "SELECT COUNT(*) FROM ValidationReports;";
            var reportsCount = Convert.ToInt32(reportCountCmd.ExecuteScalar() ?? 0);

            return new DbStatusResult(true, ResolvedDbPath, userCount, reportsCount, tables, null);
        }
        catch (Exception ex)
        {
            return new DbStatusResult(false, ResolvedDbPath, 0, 0, new List<string>(), ex.Message);
        }
    }

    private static void SeedUsers(SqliteConnection connection)
    {
        var usersToSeed = new[]
        {
            ("user-1", "user@customs-ready.com", "User@2026!", "Customs Shipper Lead", "Logistics Manager", "Shipper & Logistics Lead"),
            ("user-2", "admin@crossborder.io", "Admin@Customs2026!", "Admin Officer", "Global Customs Admin", "Compliance Administrator"),
            ("user-3", "broker@crossborder.io", "Broker@2026!", "Licensed Customs Broker", "Brokerage Operations", "Authorized Customs Broker")
        };

        foreach (var (id, email, password, fullName, role, jobTitle) in usersToSeed)
        {
            using var checkCmd = connection.CreateCommand();
            checkCmd.CommandText = "SELECT COUNT(*) FROM Users WHERE Id = @Id OR LOWER(Email) = LOWER(@Email);";
            checkCmd.Parameters.AddWithValue("@Id", id);
            checkCmd.Parameters.AddWithValue("@Email", email);
            var exists = (long)(checkCmd.ExecuteScalar() ?? 0) > 0;

            if (!exists)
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

    private static void SeedShipperProfile(SqliteConnection connection)
    {
        using var checkCmd = connection.CreateCommand();
        checkCmd.CommandText = "SELECT COUNT(*) FROM ShipperProfiles;";
        var exists = (long)(checkCmd.ExecuteScalar() ?? 0) > 0;

        if (!exists)
        {
            using var insertCmd = connection.CreateCommand();
            insertCmd.CommandText = @"
                INSERT INTO ShipperProfiles (Id, CompanyName, BrokerAccountNumber, CompanyAddress, Country, EoriNumber, Ein, IecGstNumber, DefaultShipperName, DefaultShipperContact, DefaultCurrency, DefaultIncoterms, DefaultCountryOfOrigin)
                VALUES ('default-profile', '', '', '', '', '', '', '', '', '', 'USD', 'FOB', '');
            ";
            insertCmd.ExecuteNonQuery();
        }
    }

    private static void SeedFaqs(SqliteConnection connection)
    {
        var faqs = new[]
        {
            ("faq-1", "Getting Started", "How do I get started with CrossBorder Ready?", "Upload your commercial invoice in any format (photos, scans, PDF, CSV, Excel, or text files). The AI extracts all particulars and checks customs compliance.", 1),
            ("faq-2", "Document Uploads", "Which file formats are supported?", "We support all unstructured formats: smartphone photos, handwritten chits, scanned PDFs, Excel (.xlsx/.csv), and plain text manifests without any fixed templates.", 2),
            ("faq-3", "AI Validation", "How does AI validation work?", "PaddleOCR extracts every visible line item and entity, then Qwen AI checks whether the data meets international trade clearance criteria (WCO Harmonized System codes, valid declared amounts, and verified packaging weights).", 3),
            ("faq-4", "Customs Documentation", "Why was my invoice flagged for HS code?", "Most supplier invoices omit statutory 6-digit Harmonized Tariff Schedule (HTS) codes. Customs requires this code to calculate ad-valorem duty and excise. Qwen AI recommends the code and lets you accept it in one click.", 4),
            ("faq-5", "Reports & Submission", "When are reports saved?", "Reports start at 0. Only upon completing Review & Fix and clicking 'Submit for Customs Clearance' is an official clearance certificate recorded in the SQLite database.", 5)
        };

        foreach (var (id, cat, q, a, order) in faqs)
        {
            using var checkCmd = connection.CreateCommand();
            checkCmd.CommandText = "SELECT COUNT(*) FROM FaqItems WHERE Id = @Id";
            checkCmd.Parameters.AddWithValue("@Id", id);
            var exists = (long)(checkCmd.ExecuteScalar() ?? 0) > 0;

            if (!exists)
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
