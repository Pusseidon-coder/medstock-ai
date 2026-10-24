-- Merge Inventory into Medicines (9 -> 8 tables). Safe to run once.
USE medstock_ai;
SET SQL_SAFE_UPDATES = 0;
ALTER TABLE Medicines ADD COLUMN Last_Updated DATE NULL AFTER Current_Stock;
UPDATE Medicines m JOIN Inventory i ON i.Medicine_ID = m.Medicine_ID
   SET m.Current_Stock = i.Current_Stock,
       m.Minimum_Stock = i.Minimum_Stock,
       m.Last_Updated  = i.Last_Updated;
SET SQL_SAFE_UPDATES = 1;

CREATE OR REPLACE VIEW v_stock_status AS
SELECT m.Medicine_ID, m.Medicine_Name, m.Category, m.Unit,
       m.Current_Stock, m.Minimum_Stock, m.Last_Updated,
       f.Forecast_Date, f.Predicted_Demand, f.Model,
       CASE WHEN m.Current_Stock = 0 THEN 'Out of stock'
            WHEN m.Current_Stock <= m.Minimum_Stock THEN 'Low'
            WHEN f.Predicted_Demand IS NOT NULL
                 AND m.Current_Stock - m.Minimum_Stock < f.Predicted_Demand THEN 'Forecast shortage'
            ELSE 'OK' END AS Stock_Status,
       GREATEST(0, COALESCE(f.Predicted_Demand, 0) + m.Minimum_Stock - m.Current_Stock) AS Suggested_Order
FROM Medicines m
LEFT JOIN Forecasts f
       ON f.Medicine_ID = m.Medicine_ID
      AND f.Forecast_Date = (SELECT MIN(f2.Forecast_Date) FROM Forecasts f2
                             WHERE f2.Medicine_ID = m.Medicine_ID);

DROP TABLE Inventory;

SELECT COUNT(*) AS Tables_Now FROM information_schema.tables
WHERE table_schema = 'medstock_ai' AND table_type = 'BASE TABLE';
