-- =====================================================
-- MedStock AI - App tables (run AFTER medstock_ai_excel_match.sql)
-- Adds users, dispensing log and restock requests.
-- Does NOT change the 6 Excel tables.
-- =====================================================
USE medstock_ai;

DROP TABLE IF EXISTS Restock_Requests;
DROP TABLE IF EXISTS Dispensing;
DROP TABLE IF EXISTS Users;

CREATE TABLE Users (
    User_ID        INT AUTO_INCREMENT PRIMARY KEY,
    Full_Name      VARCHAR(150) NOT NULL,
    Username       VARCHAR(50)  NOT NULL UNIQUE,
    Password_Hash  VARCHAR(255) NOT NULL,
    Role           ENUM('Pharmacist','Warehouse Officer','Hospital Manager') NOT NULL,
    Hospital_ID    INT NULL,
    Created_At     DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (Hospital_ID) REFERENCES Hospitals(Hospital_ID) ON DELETE SET NULL
) ENGINE=InnoDB;

-- Every dispensing action by a pharmacist (stock is reduced by the app in the same transaction)
CREATE TABLE Dispensing (
    Dispense_ID    INT AUTO_INCREMENT PRIMARY KEY,
    Medicine_ID    INT NOT NULL,
    Quantity       INT NOT NULL CHECK (Quantity > 0),
    User_ID        INT NOT NULL,
    Dispensed_At   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (Medicine_ID) REFERENCES Medicines(Medicine_ID),
    FOREIGN KEY (User_ID)     REFERENCES Users(User_ID),
    INDEX idx_disp_date (Dispensed_At)
) ENGINE=InnoDB;

-- Warehouse Officer -> Hospital Manager workflow
CREATE TABLE Restock_Requests (
    Request_ID     INT AUTO_INCREMENT PRIMARY KEY,
    Medicine_ID    INT NOT NULL,
    Quantity       INT NOT NULL CHECK (Quantity > 0),
    Supplier_ID    INT NULL,
    Reason         VARCHAR(255),
    Status         ENUM('Pending','Approved','Rejected') NOT NULL DEFAULT 'Pending',
    Requested_By   INT NOT NULL,
    Requested_At   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    Decided_By     INT NULL,
    Decided_At     DATETIME NULL,
    Manager_Note   VARCHAR(255),
    FOREIGN KEY (Medicine_ID)  REFERENCES Medicines(Medicine_ID),
    FOREIGN KEY (Supplier_ID)  REFERENCES Suppliers(Supplier_ID),
    FOREIGN KEY (Requested_By) REFERENCES Users(User_ID),
    FOREIGN KEY (Decided_By)   REFERENCES Users(User_ID),
    INDEX idx_req_status (Status)
) ENGINE=InnoDB;

-- Stock status + next-month AI forecast, used by the dashboards
CREATE OR REPLACE VIEW v_stock_status AS
SELECT m.Medicine_ID, m.Medicine_Name, m.Category, m.Unit,
       i.Current_Stock, i.Minimum_Stock, i.Last_Updated,
       f.Forecast_Date, f.Predicted_Demand, f.Model,
       CASE WHEN i.Current_Stock = 0 THEN 'Out of stock'
            WHEN i.Current_Stock <= i.Minimum_Stock THEN 'Low'
            WHEN f.Predicted_Demand IS NOT NULL
                 AND i.Current_Stock - i.Minimum_Stock < f.Predicted_Demand THEN 'Forecast shortage'
            ELSE 'OK' END AS Stock_Status,
       GREATEST(0, COALESCE(f.Predicted_Demand, 0) + i.Minimum_Stock - i.Current_Stock) AS Suggested_Order
FROM Medicines m
JOIN Inventory i ON i.Medicine_ID = m.Medicine_ID
LEFT JOIN Forecasts f
       ON f.Medicine_ID = m.Medicine_ID
      AND f.Forecast_Date = (SELECT MIN(f2.Forecast_Date) FROM Forecasts f2
                             WHERE f2.Medicine_ID = m.Medicine_ID);

-- Fix forecast months (source had 2026-01-02 / 01-03 instead of Feb / Mar)
SET SQL_SAFE_UPDATES = 0;
UPDATE Forecasts SET Forecast_Date = DATE_ADD('2026-01-01', INTERVAL DAY(Forecast_Date) - 1 MONTH)
WHERE Forecast_Date IN ('2026-01-02', '2026-01-03');
SET SQL_SAFE_UPDATES = 1;
