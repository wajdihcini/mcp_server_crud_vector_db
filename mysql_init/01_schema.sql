-- =============================================================================
-- GIS Tunisie — Database Schema
-- Runs automatically when the MySQL container starts for the first time.
-- =============================================================================

USE gis_tunisie;

-- Gouvernorats table
CREATE TABLE IF NOT EXISTS gouvernorats (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    code        VARCHAR(10)     NOT NULL,
    nom_ar      VARCHAR(100)    NULL,
    nom_fr      VARCHAR(100)    NOT NULL,
    region      VARCHAR(50)     NULL,
    superficie  DECIMAL(10, 2)  NULL,
    population  INT             NULL,
    chef_lieu   VARCHAR(100)    NULL,
    latitude    DECIMAL(10, 6)  NULL,
    longitude   DECIMAL(10, 6)  NULL,
    created_at  TIMESTAMP       NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- View: top gouvernorats by population
CREATE OR REPLACE VIEW v_top_population AS
    SELECT *
    FROM gouvernorats
    ORDER BY population DESC;

-- =============================================================================
-- Seed data — 24 Tunisian gouvernorats
-- =============================================================================
INSERT IGNORE INTO gouvernorats
    (code, nom_ar, nom_fr, region, superficie, population, chef_lieu, latitude, longitude)
VALUES
    ('TUN',  'تونس',        'Tunis',        'Nord-Est',  346.00,  1056247, 'Tunis',          36.818897, 10.165820),
    ('ARY',  'أريانة',      'Ariana',       'Nord-Est',  398.00,   422246, 'Ariana',         36.860000, 10.193333),
    ('BEN',  'بن عروس',     'Ben Arous',    'Nord-Est',  761.00,   628558, 'Ben Arous',      36.753333, 10.228333),
    ('MAN',  'منوبة',       'Manouba',      'Nord-Est',  1137.00,  364145, 'Manouba',        36.810000, 10.093333),
    ('NAB',  'نابل',        'Nabeul',       'Nord-Est',  2788.00,  700418, 'Nabeul',         36.451389, 10.729167),
    ('ZAG',  'زغوان',       'Zaghouan',     'Nord-Est',  2768.00,  175593, 'Zaghouan',       36.402778, 10.142778),
    ('BIZ',  'بنزرت',       'Bizerte',      'Nord-Ouest', 3685.00, 568221, 'Bizerte',        37.276389, 9.873889),
    ('BEJ',  'باجة',        'Béja',         'Nord-Ouest', 3558.00, 303277, 'Béja',           36.725556, 9.181667),
    ('JEN',  'جندوبة',      'Jendouba',     'Nord-Ouest', 3102.00, 422476, 'Jendouba',       36.501111, 8.777778),
    ('KEF',  'الكاف',       'Le Kef',       'Nord-Ouest', 4965.00, 257553, 'Le Kef',         36.182500, 8.714722),
    ('SIL',  'سليانة',      'Siliana',      'Nord-Ouest', 4631.00, 238668, 'Siliana',        36.084722, 9.370556),
    ('SOU',  'سوسة',        'Sousse',       'Centre-Est', 2669.00, 674971, 'Sousse',         35.825000, 10.636389),
    ('MON',  'المنستير',    'Monastir',     'Centre-Est', 1019.00, 546300, 'Monastir',       35.778333, 10.826389),
    ('MAH',  'المهدية',     'Mahdia',       'Centre-Est', 2966.00, 394416, 'Mahdia',         35.503333, 11.062222),
    ('SFA',  'صفاقس',       'Sfax',         'Centre-Est', 7545.00, 955421, 'Sfax',           34.740000, 10.760000),
    ('KAI',  'القيروان',    'Kairouan',     'Centre-Ouest',6712.00, 570559,'Kairouan',       35.678056, 10.100556),
    ('KAS',  'القصرين',     'Kasserine',    'Centre-Ouest',8066.00, 439243,'Kasserine',      35.166944, 8.836389),
    ('SID',  'سيدي بوزيد',  'Sidi Bouzid',  'Centre-Ouest',7405.00, 434842,'Sidi Bouzid',   35.038056, 9.484722),
    ('GAB',  'قابس',        'Gabès',        'Sud-Est',   7175.00,  374300, 'Gabès',          33.882500, 9.137778),
    ('MEG',  'مدنين',       'Médenine',     'Sud-Est',   8588.00,  490307, 'Médenine',       33.354167, 10.496389),
    ('TAT',  'تطاوين',      'Tataouine',    'Sud-Est',   38889.00, 163369, 'Tataouine',      32.921944, 10.450556),
    ('GAS',  'قفصة',        'Gafsa',        'Sud-Ouest', 8990.00,  369452, 'Gafsa',          34.425000, 8.784444),
    ('TOZ',  'توزر',        'Tozeur',       'Sud-Ouest', 4719.00,  109848, 'Tozeur',         33.919722, 8.133611),
    ('KEB',  'قبلي',        'Kébili',       'Sud-Ouest', 22084.00, 154350, 'Kébili',         33.705000, 8.963889);
