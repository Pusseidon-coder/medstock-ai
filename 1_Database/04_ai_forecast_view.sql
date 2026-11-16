-- MedStock AI - stock status view that uses the AI model's forecast when available.
-- Safe to run any time (the website also applies it automatically on start).
-- For each medicine it takes the earliest forecast month, preferring forecasts produced
-- by the AI module (XGBoost / baselines) over the original Excel forecasts.
USE medstock_ai;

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
       ON f.Forecast_ID = (
          SELECT f2.Forecast_ID FROM Forecasts f2
          WHERE f2.Medicine_ID = m.Medicine_ID
          ORDER BY (f2.Model IN ('XGBoost','Gradient Boosting','Naive','Moving Average','CNN','LSTM','CNN-LSTM')) DESC,
                   f2.Forecast_Date, f2.Forecast_ID DESC
          LIMIT 1);
