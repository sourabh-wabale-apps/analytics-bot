# config.py
"""
BatteryPool Analytics Bot - Configuration
Contains all BigQuery queries, business rules, and constants
"""

BIGQUERY_PROJECT = "batterypoolapp"

# =============================================================================
# TABLE 1 — Driver Details
# =============================================================================
QUERY_DRIVER_DETAILS = """
WITH ranked AS (
  SELECT *,
    ROW_NUMBER() OVER (
      PARTITION BY document_id ORDER BY timestamp DESC
    ) AS rn
  FROM batterypoolapp.firestore_export.Baas_DriverDetails_raw_changelog
)
SELECT
  JSON_VALUE(data, '$.name')                                    AS Name,
  JSON_VALUE(data, '$.driverId')                                AS Driver_Id,
  JSON_VALUE(data, '$.email')                                   AS Email,
  JSON_VALUE(data, '$.phoneNumber')                             AS Contact_Number,
  JSON_VALUE(data, '$.city')                                    AS City,
  JSON_VALUE(data, '$.penaltyFee')                                   AS Daily_EMI,
  IFNULL(JSON_VALUE(data, '$.driverOrganization'), '-')         AS Organization,
  JSON_VALUE(data, '$.vehicleCategory')                         AS Vehicle_Category,
  DATETIME(createdAt, 'Asia/Kolkata')                           AS Created_Date,
  ARRAY_TO_STRING(
    ARRAY(SELECT SAFE_CAST(x AS STRING)
          FROM UNNEST(JSON_EXTRACT_ARRAY(data, '$.swapFeeArr')) AS x), ','
  ) AS SwapFee,
  ARRAY_TO_STRING(
    ARRAY(SELECT SAFE_CAST(x AS STRING)
          FROM UNNEST(JSON_EXTRACT_ARRAY(data, '$._3WBatteries')) AS x), ','
  ) AS Batteries,
  JSON_VALUE(data, '$.driverCurrentStatus')                     AS Driver_CurrentStatus
FROM ranked
WHERE rn = 1
  AND JSON_VALUE(data, '$.driverId') IS NOT NULL
  AND JSON_VALUE(data, '$.name') IS NOT NULL
  AND TRIM(JSON_VALUE(data, '$.driverId')) != ''
  AND TRIM(JSON_VALUE(data, '$.name')) != ''
  AND LOWER(TRIM(IFNULL(JSON_VALUE(data, '$.driverId'), ''))) NOT LIKE '%test%'
  AND LOWER(TRIM(IFNULL(JSON_VALUE(data, '$.name'), ''))) NOT LIKE '%test%'
  AND LOWER(TRIM(IFNULL(JSON_VALUE(data, '$.driverOrganization'), '-'))) IN ('amu', 'lto', 'urja', 'mooving','finayo')
  AND LOWER(TRIM(IFNULL(JSON_VALUE(data, '$.driverCurrentStatus'), ''))) NOT LIKE '%offboarded%'
"""

# =============================================================================
# TABLE 2 — SP Plans
# =============================================================================
QUERY_SP_PLANS = """
WITH ranked AS (
  SELECT *,
    ROW_NUMBER() OVER (PARTITION BY document_id ORDER BY timestamp DESC) AS rn
  FROM `batterypoolapp.firestore_export.Baas_SPAssignmentLogs_raw_changelog`
  WHERE
    LOWER(TRIM(IFNULL(JSON_VALUE(data, '$.driverName'), ''))) IS NOT NULL
    AND LOWER(TRIM(IFNULL(JSON_VALUE(data, '$.driverId'), ''))) IS NOT NULL
    AND LOWER(TRIM(IFNULL(JSON_VALUE(data, '$.driverId'), ''))) NOT LIKE '%test%'
    AND LOWER(TRIM(IFNULL(JSON_VALUE(data, '$.driverName'), ''))) NOT LIKE '%test%'
    AND LOWER(TRIM(IFNULL(JSON_VALUE(data, '$.driverName'), ''))) NOT LIKE ''
    AND LOWER(TRIM(IFNULL(JSON_VALUE(data, '$.driverId'), ''))) NOT LIKE ''
),
active_drivers AS (
  SELECT JSON_VALUE(data, '$.driverId') AS Driver_Id
  FROM (
    SELECT *,
      ROW_NUMBER() OVER (PARTITION BY document_id ORDER BY timestamp DESC) AS rn
    FROM batterypoolapp.firestore_export.Baas_DriverDetails_raw_changelog
  ) ranked
  WHERE rn = 1
    AND JSON_VALUE(data, '$.driverId') IS NOT NULL
    AND JSON_VALUE(data, '$.name') IS NOT NULL
    AND TRIM(JSON_VALUE(data, '$.driverId')) != ''
    AND TRIM(JSON_VALUE(data, '$.name')) != ''
    AND LOWER(TRIM(IFNULL(JSON_VALUE(data, '$.driverId'), ''))) NOT LIKE '%test%'
    AND LOWER(TRIM(IFNULL(JSON_VALUE(data, '$.name'), ''))) NOT LIKE '%test%'
    AND LOWER(TRIM(IFNULL(JSON_VALUE(data, '$.driverOrganization'), '-'))) IN ('amu', 'lto', 'urja', 'mooving','finayo')
    AND LOWER(TRIM(IFNULL(JSON_VALUE(data, '$.driverCurrentStatus'), ''))) NOT LIKE '%offboarded%'
)
SELECT
  IFNULL(JSON_VALUE(data, '$.driverName'), '-')                         AS Driver_Name,
  IFNULL(JSON_VALUE(data, '$.driverId'), '-')                           AS Driver_Id,
  IFNULL(JSON_VALUE(data, '$.planDetails.planName'), '-')               AS Plan_Name,
  IFNULL(JSON_VALUE(data, '$.planDetails.planId'), '-')                 AS Plan_Id,
  IFNULL(JSON_VALUE(data, '$.planDetails.validity'), '-')               AS Validity,
  DATETIME(createdAt, 'Asia/Kolkata')                                   AS Plan_CreatedAt,
  IFNULL(
    FORMAT_DATE('%d-%m-%Y', DATE(createdAt, 'Asia/Kolkata')),
  '-') AS Valid_From,
  IFNULL(
    FORMAT_DATE('%d-%m-%y', DATE(TIMESTAMP_SECONDS(CAST(JSON_VALUE(data, '$.validTill._seconds') AS INT64)), 'Asia/Kolkata')),
  '-') AS Valid_Upto,
  CASE
    WHEN JSON_VALUE(data, '$.planActive') = 'true'  THEN 'Active'
    WHEN JSON_VALUE(data, '$.planActive') = 'false' THEN 'Expired'
    ELSE '-'
  END AS Status,
  SAFE_CAST(JSON_VALUE(data, '$.planDetails.subscriptionAmount') AS FLOAT64) AS Amount,
  IFNULL(CAST(JSON_VALUE(data, '$.planDetails.subscriptionAmount') AS STRING), '-') AS Plan_Amount,
  SAFE_CAST(JSON_VALUE(data, '$.planDetails.validity') AS INT64)           AS Validity_Days,
  CASE
    WHEN SAFE_CAST(JSON_VALUE(data, '$.planDetails.validity') AS INT64) > 3 THEN 'Monthly Plan'
    ELSE 'Daily Payment'
  END AS Plan_Type
FROM ranked
WHERE rn = 1
  AND JSON_VALUE(data, '$.driverId') IN (SELECT Driver_Id FROM active_drivers)
ORDER BY DATE(createdAt, 'Asia/Kolkata') ASC
"""

# =============================================================================
# TABLE 3 — Payments
# =============================================================================
QUERY_PAYMENTS = """
WITH CTE AS (
  SELECT
    IFNULL(FORMAT_DATE('%Y-%m-%d', DATE(createdAt, 'Asia/Kolkata')), '-')  AS Date_of_Payment,
    IFNULL(FORMAT_TIME('%H:%M:%S', TIME(DATETIME(createdAt, 'Asia/Kolkata'))), '-') AS Payment_Time,
    IFNULL(JSON_VALUE(data, '$.driverId'), '-')                                  AS Driver_ID,
    IFNULL(COALESCE(JSON_VALUE(data, '$.notes.name'), JSON_VALUE(data, '$.driverName')), '-') AS Driver_Name,
    IFNULL(JSON_VALUE(data, '$.method'), '-')                                    AS Payment_Method,
    IFNULL(COALESCE(JSON_VALUE(data, '$.paymentFor'), JSON_VALUE(data, '$.userType')), '-') AS Payment_For,
    IFNULL(JSON_VALUE(data, '$.status'), '-')                                    AS Payment_Status,
    IFNULL(
      COALESCE(
        CAST(JSON_VALUE(data, '$.paymentAmount') AS FLOAT64),
        CAST(JSON_VALUE(data, '$.amount') AS FLOAT64),
        CAST(JSON_VALUE(data, '$.amount_paid') AS FLOAT64)
      ), 0
    )                                                                    AS Amount_Paid,
    IFNULL(JSON_VALUE(data, '$.description'), '-')                               AS Description,
    IFNULL(JSON_VALUE(data, '$.order_id'), '-')                                  AS Order_Id,
    DATETIME(createdAt, 'Asia/Kolkata')                                          AS Created_At,
    CASE
      WHEN JSON_VALUE(data, '$.paymentFor') IS NOT NULL THEN 'Driver'
      WHEN JSON_VALUE(data, '$.userType')   IS NOT NULL THEN 'Partner'
      ELSE '-'
    END AS Record_Type
  FROM (
    SELECT *,
      ROW_NUMBER() OVER (PARTITION BY document_id ORDER BY timestamp DESC) AS rn
    FROM `batterypoolapp.firestore_export.Baas_PaymentTransactions_raw_changelog`
    WHERE createdAt IS NOT NULL
      AND LOWER(TRIM(IFNULL(JSON_VALUE(data, '$.driverId'), '')))    NOT LIKE '%test%'
      AND LOWER(TRIM(IFNULL(JSON_VALUE(data, '$.notes.name'), '')))  NOT LIKE '%test%'
      AND LOWER(TRIM(IFNULL(JSON_VALUE(data, '$.partnerId'), '')))   NOT LIKE '%test%'
      AND LOWER(TRIM(IFNULL(JSON_VALUE(data, '$.partnerName'), ''))) NOT LIKE '%test%'
  )
  WHERE rn = 1
),
active_drivers AS (
  SELECT JSON_VALUE(data, '$.driverId') AS Driver_Id
  FROM (
    SELECT *,
      ROW_NUMBER() OVER (PARTITION BY document_id ORDER BY timestamp DESC) AS rn
    FROM batterypoolapp.firestore_export.Baas_DriverDetails_raw_changelog
  ) ranked
  WHERE rn = 1
    AND JSON_VALUE(data, '$.driverId') IS NOT NULL
    AND JSON_VALUE(data, '$.name') IS NOT NULL
    AND TRIM(JSON_VALUE(data, '$.driverId')) != ''
    AND TRIM(JSON_VALUE(data, '$.name')) != ''
    AND LOWER(TRIM(IFNULL(JSON_VALUE(data, '$.driverId'), ''))) NOT LIKE '%test%'
    AND LOWER(TRIM(IFNULL(JSON_VALUE(data, '$.name'), ''))) NOT LIKE '%test%'
    AND LOWER(TRIM(IFNULL(JSON_VALUE(data, '$.driverOrganization'), '-'))) IN ('amu', 'lto', 'urja', 'mooving','finayo')
    AND LOWER(TRIM(IFNULL(JSON_VALUE(data, '$.driverCurrentStatus'), ''))) NOT LIKE '%offboarded%'
)
SELECT * FROM CTE
WHERE Record_Type = 'Driver'
  AND Payment_Status = 'captured'
  AND Description NOT LIKE '%subscription%'
  AND Driver_ID IN (SELECT Driver_Id FROM active_drivers)
"""

# =============================================================================
# TABLE 4 — New Onboarding
# =============================================================================
QUERY_NEW_ONBOARDING = """
WITH active_drivers AS (
  SELECT JSON_VALUE(data, '$.driverId') AS Driver_Id
  FROM (
    SELECT *,
      ROW_NUMBER() OVER (PARTITION BY document_id ORDER BY timestamp DESC) AS rn
    FROM batterypoolapp.firestore_export.Baas_DriverDetails_raw_changelog
  ) ranked
  WHERE rn = 1
    AND JSON_VALUE(data, '$.driverId') IS NOT NULL
    AND JSON_VALUE(data, '$.name') IS NOT NULL
    AND TRIM(JSON_VALUE(data, '$.driverId')) != ''
    AND TRIM(JSON_VALUE(data, '$.name')) != ''
    AND LOWER(TRIM(IFNULL(JSON_VALUE(data, '$.driverId'), ''))) NOT LIKE '%test%'
    AND LOWER(TRIM(IFNULL(JSON_VALUE(data, '$.name'), ''))) NOT LIKE '%test%'
    AND LOWER(TRIM(IFNULL(JSON_VALUE(data, '$.driverOrganization'), '-'))) IN ('amu', 'lto', 'urja', 'mooving','finayo')
    AND LOWER(TRIM(IFNULL(JSON_VALUE(data, '$.driverCurrentStatus'), ''))) NOT LIKE '%offboarded%'
)
SELECT
  CASE
    WHEN JSON_VALUE(data, '$.driverId') = 'V-3W-IND-0684'
    THEN DATETIME(TIMESTAMP('2026-03-28 20:55:16'))
    ELSE DATETIME(TIMESTAMP_SECONDS(CAST(JSON_VALUE(data, '$.createdAt._seconds') AS INT64)))
  END AS Date_Time,
  JSON_VALUE(data, '$.createdBy') AS Email,
  CASE
    WHEN JSON_VALUE(data, '$.city') = 'INDORE'    THEN 'Indore'
    WHEN JSON_VALUE(data, '$.city') = 'BHOPAL'    THEN 'Bhopal'
    WHEN JSON_VALUE(data, '$.city') = 'UJJAIN'    THEN 'Ujjain'
    WHEN JSON_VALUE(data, '$.city') = 'JAIPUR'    THEN 'Jaipur'
    WHEN JSON_VALUE(data, '$.city') = 'KHATU'     THEN 'Khatu'
    WHEN JSON_VALUE(data, '$.city') = 'DABRA'     THEN 'Dabra'
    WHEN JSON_VALUE(data, '$.city') = 'DEWAS'     THEN 'Dewas'
    WHEN JSON_VALUE(data, '$.city') = 'FARIDABAD' THEN 'Faridabad'
    WHEN JSON_VALUE(data, '$.city') = 'GURGAON'   THEN 'Gurgaon'
    WHEN JSON_VALUE(data, '$.city') = 'GWALIOR'   THEN 'Gwalior'
    WHEN JSON_VALUE(data, '$.city') = 'SHIVPURI'  THEN 'Shivpuri'
  END AS City,
  JSON_VALUE(data, '$.driverDetails.driverName')            AS Driver_Name,
  JSON_VALUE(data, '$.driverDetails.mobileNumber')          AS Mobile_Number,
  JSON_VALUE(data, '$.driverDetails.alternateMobileNumber') AS Alternate_Number,
  CASE
    WHEN LOWER(TRIM(JSON_VALUE(data, '$.driverDetails.driverName'))) = 'matadeen meena'
    THEN 'V-3W-JAI-0173'
    ELSE JSON_VALUE(data, '$.driverId')
  END AS Driver_ID,
  CASE
    WHEN LOWER(JSON_VALUE(data,'$.referral.source')) = 'bdteam'          THEN 'BD Team'
    WHEN LOWER(JSON_VALUE(data,'$.referral.source')) = 'operationteam'   THEN 'BatteryPool Operations'
    WHEN LOWER(JSON_VALUE(data,'$.referral.source')) = 'channelpartner'  THEN 'Channel Partner'
  END AS Referral_By,
  JSON_VALUE(data,'$.referral.channelPartnerCode') AS CP_Code,
  COALESCE(
    JSON_VALUE(data,'$.referral.bdTeamMember'),
    JSON_VALUE(data,'$.referral.operationsTeamMember')
  ) AS Referral_PersonName,
  CASE
    WHEN LOWER(JSON_VALUE(data,'$.loanSummary.financier')) = 'lto'     THEN '100AH LTO'
    WHEN LOWER(JSON_VALUE(data,'$.loanSummary.financier')) = 'amu'     THEN '100AH AMU'
    WHEN LOWER(JSON_VALUE(data,'$.loanSummary.financier')) = 'urja'    THEN '100AH Urja'
    WHEN LOWER(JSON_VALUE(data,'$.loanSummary.financier')) = 'mooving' THEN '100AH Mooving'
  END AS Battery_Type,
  JSON_VALUE(data,'$.chargerId')  AS Charger_ID,
  JSON_VALUE(data,'$.batteryId')  AS Battery_ID,
  CASE
    WHEN JSON_VALUE(data, '$.driverId') = 'V-3W-KTU-0009' THEN '12500'
    ELSE JSON_VALUE(data,'$.loanSummary.downPayment')
  END AS Down_Payment,
  CASE
    WHEN CAST(JSON_VALUE(data,'$.loanSummary.tenure') AS INT64) = 12 THEN '12 Month'
    WHEN CAST(JSON_VALUE(data,'$.loanSummary.tenure') AS INT64) = 18 THEN '18 Month'
    WHEN CAST(JSON_VALUE(data,'$.loanSummary.tenure') AS INT64) = 24 THEN '24 Month'
  END AS Tenure_Period,
  CASE WHEN LOWER(JSON_VALUE(data,'$.harnessType')) = 'short' THEN 'Yes' ELSE '' END AS Short_Harness,
  CASE WHEN LOWER(JSON_VALUE(data,'$.harnessType')) = 'long'  THEN 'Yes' ELSE '' END AS Long_Harness,
  CASE WHEN LOWER(JSON_VALUE(data,'$.socMeterInstalled')) = 'true' THEN 'Yes' ELSE '' END AS SOC_Meter_Installed,
  JSON_VALUE(data,'$.referral.referralAmount')   AS Amount_provided_during_onb,
  JSON_VALUE(data,'$.prn')                       AS PRN_Number,
  JSON_VALUE(data,'$.moveOrderNumber')           AS Move_Order_Number,
  JSON_VALUE(data,'$.loanSummary.emi.daily')     AS Daily_EMI,
  JSON_VALUE(data,'$.loanSummary.emi.monthly')   AS Monthly_EMI,
  CASE
    WHEN CAST(JSON_VALUE(data,'$.loanSummary.downPayment') AS INT64) IN (8000,8500,9000,9500)
         AND PARSE_DATE('%y%m%d', SUBSTR(JSON_VALUE(data,'$.prn'), 5, 6)) < DATE '2024-08-01'
    THEN 63950
    WHEN CAST(JSON_VALUE(data,'$.loanSummary.downPayment') AS INT64) IN (8500,9000,9500,10000)
         AND PARSE_DATE('%y%m%d', SUBSTR(JSON_VALUE(data,'$.prn'), 5, 6)) >= DATE '2024-08-01'
    THEN 67600
    ELSE CAST(JSON_VALUE(data,'$.loanSummary.invoiceValue') AS INT64)
  END AS Invoice_Value,
  JSON_VALUE(data,'$.formFilledBy') AS Form_Filled_By,
  'new_form' AS Source
FROM batterypoolapp.fsbq_los_onboarding.driverOnboarding_raw_latest
WHERE LOWER(JSON_VALUE(data, '$.driverDetails.driverName')) NOT LIKE '%test%'
  AND LOWER(JSON_VALUE(data, '$.driverId')) NOT LIKE '%test%'
  AND JSON_VALUE(data, '$.driverId') NOT LIKE '%V-3W-KTU-0009%'
  AND JSON_VALUE(data, '$.driverId') IN (SELECT Driver_Id FROM active_drivers)
ORDER BY Date_Time ASC
"""


# =============================================================================
# Business Rules for Claude
# =============================================================================
BUSINESS_RULES = """
=== BATTERYPOOL LEASE-TO-OWN BUSINESS RULES — READ CAREFULLY ===

OVERVIEW:
BatteryPool operates a lease-to-own business model for electric vehicle (EV) batteries. Drivers lease batteries and pay EMIs (Equated Monthly Installments) in daily, monthly, or weekly formats to eventually own the battery. The business focuses on three-wheeler vehicles in tier-2/3 cities, partnering with financiers (AMU, LTO, URJA, MOOVING, FINAYO) for financing.

POINT-WISE BUSINESS RULES:

1. **Business Model**: Lease-to-own financing where drivers pay EMIs over 12-24 months to own the battery. No ownership transfer until full payment.

2. **Payment Structures**:
   - Daily EMI: Drivers pay a fixed amount per day for battery usage.
   - Monthly EMI: Drivers pay a lump sum monthly for the entire month.
   - Weekly EMI: Planned feature for weekly payments (not yet implemented).

3. **Financing Partners**: Only work with approved financiers: AMU (100AH AMU), LTO (100AH LTO), URJA (100AH Urja), MOOVING (100AH Mooving), FINAYO. Each provides different battery types and terms.

4. **Driver Onboarding**:
   - Requires down payment (typically 8,000-10,000 INR).
   - Includes battery installation, harness setup (short/long), SOC meter installation.
   - Generates unique Driver_ID (format: V-3W-CITYCODE-NUMBER, e.g., V-3W-IND-0001).
   - Referral system with BD Team, Operations Team, or Channel Partners.

5. **Battery Types and Accessories**:
   - Battery types: 100AH LTO, 100AH AMU, 100AH Urja, 100AH Mooving.
   - Accessories: Short harness, long harness, SOC meter (State of Charge meter).
   - Invoice value varies by down payment and onboarding date.

6. **Payment Collection**:
   - Daily payments tracked in 'payments' table.
   - Monthly/weekly plans in 'sp_plans' table.
   - Manual Daily Payments: Drivers can make manual payments that may not be linked to a plan, recorded in 'sp_plans' table.
   - Deduplication: If same Driver_ID + Date + Amount appears in both tables, prefer 'sp_plans' entry.

7. **Revenue Calculation**:
   - Use 'Amount_Paid' from payments/sp_plans for all revenue metrics.

8. **Driver Status**:
   - 'Onboarded/Active': Currently leasing and paying.
   - 'Offboarded': Stopped payments or completed ownership.
   - 'On-Leave' : This is an very rare condition where may be due to service issue or may be due to some internal duscussion if we dont want to collect an emi from driver in that case we put driver on Leave for that perticular days due to which the driver unpaid emi does not get reflected in our system and driver also does not get any penalty for that unpaid emi.
   - Only analyze active drivers for current operations.
   - but if a driver is offbooarded then consider that driver also till its offboarding date (consider offboarding date as a date where driver made his last payment and his current status is offboarded)

9. **City Ecosystem**:
   - Cities: Indore (IND), Bhopal (BHO), Ujjain (UJJ), Jaipur (JAI), Gwalior (GWA) etc.

10. **Data Quality Rules**:
    - Filter out any entries with 'test' in Driver_ID, Name, or Partner_ID.
    - Ensure Driver_ID and Name are not null/empty.
    - Use latest record per document_id (rn=1).

11. **EMI Calculation**:
    - Daily EMI = Monthly_EMI / 30 (approximate)
    - Daily emi is not exactly as monthly emi i will tell you why so in case where daily EMI is 5500. then if we devide it by 30 then it will be 183.33 but in actual case it is 185 because we apply rounnd up and ceiling of 5 on the daily emi but we dont have to worry abount that as daily_EMI is present in Drivers Details and also in New_Onboarding form the Daily EMI as well as the Monthly EMI if the driver is mentioned
    - Total tenure: 12 or 18 or 24 months based on loan summary.
    - Invoice value adjusted based on down payment and date.


13. **Geographic Focus**:
    - Primary cities: Indore, Bhopal, Ujjain, Jaipur, etc.
    - States: Madhya Pradesh (MP), Rajasthan (RJ), etc.

14. **Plan Types**:
    - Monthly Plan: Validity > 3 days, subscription-based.
    - Daily Payment: Validity <= 3 days, pay-per-use.

15. **Referral and Incentives**:
    - Referrals from BD Team, Operations, Channel Partners.
    - CP Code for channel partner tracking.
    - Amount provided during onboarding as incentives.

16. **Vehicle Categories**:
    - Primarily three-wheelers (3W).
    - Vehicle category determines battery compatibility.

17. **Financial Metrics**:
    - Total revenue = Sum of Amount_Paid.
    - Default risk: Drivers missing payments, drivers who have not made any payments in last 7 days or more.

18. **Operational KPIs**:
    - Onboarding rate per month.
    - Payment collection rate.
    - Driver Behaviour.
    - impound cases (drivers with no payments for 7 or more days)

19. **Data Tables**:
    - drivers: Master driver info.
    - sp_plans: Plan purchases and manual entries.
    - payments: Daily transactions.
    - onboarding: Onboarding records (new + old).

20. **Deduplication**:
    - Remove duplicate payments between sp_plans and payments tables.
    - Prefer sp_plans for overlapping entries.

21. **Date Handling**:
    - All dates in Asia/Kolkata timezone.
    - Use createdAt for transaction timing.

22. **Currency**: All amounts in INR (Indian Rupees).

23. **Weekly Plans**: Not yet implemented, but planned for future expansion.

24. **Battery Lifecycle**: Batteries leased and eventually owned by drivers.

26. **Driver Segmentation**: By city, organization, plan type, payment frequency.

27. **Risk Management**: Monitor drivers with missed payments, impound cases where impound cases = drivers with no payments for 7 or more days.

29. **Technology**: Use BigQuery for data storage, Streamlit for analytics dashboard.

30. **Compliance**: Ensure all transactions are captured, no test data in production analysis.

31. *Last Payment Date of Monthly Drivers* :  so the last payment date of monthly drivers is the date which is valid_upto date which is the expiry date of his plan so till that date the driver has made the payment

TABLE DETAILS:
- drivers: Driver_Id unique key, includes organization, status.
- sp_plans: Plan purchases, amounts, validity.
- payments: Daily payments, use Amount_Paid only.
- onboarding: Onboarding details, EMIs, down payments.

IMPORTANT: Always filter out test entries. Use active drivers for current metrics.
"""
