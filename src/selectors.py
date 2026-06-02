"""My Payment Vault UI selectors."""

from selenium.webdriver.common.by import By

# Cookies banner
COOKIE_ACCEPT = (By.XPATH, "//button[contains(.,'Accept')]")
COOKIE_ACCEPT_ALT = (
    By.XPATH,
    "//*[contains(@class,'truste') or contains(@id,'cookie')]//button[contains(.,'Accept')]",
)

# Token login page
TOKEN_CONTINUE = (By.XPATH, "//button[contains(.,'Continue')]")
TOKEN_INPUT = (
    By.XPATH,
    "//input[contains(@placeholder,'Digital Token') or contains(@name,'token') or contains(@id,'token')]",
)
TOKEN_ALREADY_ADDED = (
    By.XPATH,
    "//*[contains(.,'already been added to an Account')]",
)

# Identity verification (email code)
IDENTITY_VERIFY_HEADING = (By.XPATH, "//*[contains(.,'Verify Your Identity')]")
VERIFICATION_CODE_INPUT = (
    By.XPATH,
    "//input[contains(@placeholder,'Verification') or "
    "contains(translate(@name,'CODE','code'),'code') or "
    "contains(translate(@id,'CODE','code'),'code')]",
)
VERIFY_BUTTON = (By.XPATH, "//button[contains(.,'Verify')]")

# Username login (fallback)
USERNAME_TAB = (By.XPATH, "//a[contains(.,'Username')]")
USERNAME_INPUT = (By.ID, "UserName")
PASSWORD_INPUT = (By.ID, "Password")
SHOW_PASSWORD = (By.ID, "showpwd")
LOGIN_SUBMIT = (By.XPATH, "//button[@type='submit' or contains(.,'Continue') or contains(.,'Log')]")

# Saved tokens dashboard
SAVED_TOKENS_HEADING = (By.XPATH, "//*[contains(.,'Saved Tokens')]")
PROGRAM_DETAILS = (By.XPATH, "//button[contains(.,'Program Details')]")

# Redemption options page ("Select an Option Below")
REDEMPTION_OPTIONS_HEADING = (By.XPATH, "//*[contains(.,'Select an Option Below')]")
SAVE_FOR_LATER_OPTION = (By.XPATH, "//*[contains(.,'Save for Later')]")
SAVE_FOR_LATER_SELECT = (
    By.XPATH,
    "(//*[contains(.,'Save for Later')]/following::button[contains(.,'Select')])[1]",
)

# Redemption flow (confirmed)
SAVE_FOR_LATER = (By.ID, "RedemptionOptions.Btn.Select_BANK")
SAVE_FOR_LATER_ALT = (
    By.XPATH,
    "/html/body/div[2]/div[1]/div[1]/div/form/div[2]/div/div[2]/div/div[4]/div[3]/div[2]/div/button[1]",
)

# Success page (Save for Later completed — no further steps needed)
SUCCESS_HEADING = (By.XPATH, "//*[contains(.,'Success!') or contains(.,'success')][@*]")
SUCCESS_SAVE_FOR_LATER = (
    By.XPATH,
    "//*[contains(.,'has been saved') or contains(.,'saved to combine')]",
)

SCROLL_TO_BOTTOM = (By.XPATH, '//*[@id="site-agreement-terms"]/div/div/div[3]/a')
ACCEPT_TERMS = (By.ID, "MyWallet.Btn.Agree")
CONFIRM = (By.ID, "RedemptionConfirm.Btn.Confirm")
CONFIRM_ALT = (
    By.XPATH,
    "/html/body/div[2]/div/div[1]/div/form/div[2]/div/div[3]/button[1]",
)

# Guard: combine dashboard on Saved Tokens page (not Save for Later option text)
COMBINE_DASHBOARD = (
    By.XPATH,
    "//*[contains(.,'Combine selected tokens into one card')]",
)

# Login security challenge — Google reCAPTCHA Enterprise (invisible)
BOT_CHECK_LOADING = (By.CSS_SELECTOR, ".loading")
LOGIN_CHALLENGE_ERROR = (By.XPATH, "//*[contains(.,'Please complete the challenge')]")
LOGIN_CHALLENGE = (
    By.XPATH,
    "//iframe[contains(@src,'recaptcha') or contains(@title,'reCAPTCHA')]"
    " | //*[contains(.,'Please complete the challenge')]"
    " | //*[contains(.,'security challenge') or contains(.,'verify you are human')]",
)

SAVE_FOR_LATER_SELECTORS = (
    SAVE_FOR_LATER,
    SAVE_FOR_LATER_SELECT,
    SAVE_FOR_LATER_ALT,
)
SCROLL_SELECTORS = (SCROLL_TO_BOTTOM,)
ACCEPT_TERMS_SELECTORS = (ACCEPT_TERMS,)
CONFIRM_SELECTORS = (CONFIRM, CONFIRM_ALT)
COOKIE_SELECTORS = (COOKIE_ACCEPT, COOKIE_ACCEPT_ALT)
CONTINUE_SELECTORS = (TOKEN_CONTINUE, LOGIN_SUBMIT)

PAGE_READY_SELECTORS = (
    TOKEN_INPUT,
    IDENTITY_VERIFY_HEADING,
    SAVE_FOR_LATER,
    SAVE_FOR_LATER_OPTION,
    REDEMPTION_OPTIONS_HEADING,
    SAVED_TOKENS_HEADING,
    USERNAME_INPUT,
    TOKEN_CONTINUE,
)
