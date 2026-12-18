"""My Payment Vault UI selectors."""

from selenium.webdriver.common.by import By

# Login page — token already claimed error
TOKEN_ALREADY_USED = (
    By.XPATH,
    "//*[@id='frmLogin']/div/div[1]/ul/li",
)
TOKEN_ALREADY_USED_TEXT = "has already been added to an account"

# Expired / unusable token (Digital Wallet login module, no password form)
TOKEN_EXPIRED_MODULE = (By.ID, "DIGITALWALLET_LOGIN_MODULE")
TOKEN_EXPIRED_MSG = (
    By.XPATH,
    '//*[@id="DIGITALWALLET_LOGIN_MODULE"]//p[1]',
)
TOKEN_DEAD_PHRASES = (
    "has already been added to an account",
    "has expired",
    "payment you have tried",
    "to access has expired",
    "ha caducado",
    "ha expirado",
)

# Cookies banner
COOKIE_ACCEPT = (By.XPATH, "//button[contains(.,'Accept')]")
COOKIE_ACCEPT_ALT = (
    By.XPATH,
    "//*[contains(@class,'truste') or contains(@id,'cookie')]//button[contains(.,'Accept')]",
)

# Saved tokens dashboard (fallback if session lands here instead of redemption)
SAVED_TOKENS_HEADING = (
    By.XPATH,
    "//*[contains(.,'Saved Tokens') or contains(.,'Identificadores guardados')]",
)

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

SAVE_FOR_LATER_SELECTORS = (
    SAVE_FOR_LATER,
    SAVE_FOR_LATER_SELECT,
    SAVE_FOR_LATER_ALT,
)
SCROLL_SELECTORS = (SCROLL_TO_BOTTOM,)
ACCEPT_TERMS_SELECTORS = (ACCEPT_TERMS,)
CONFIRM_SELECTORS = (CONFIRM, CONFIRM_ALT)
COOKIE_SELECTORS = (COOKIE_ACCEPT, COOKIE_ACCEPT_ALT)

# MyWallet saved tokens list (combine flow)
MYWALLET_SHOW_SAVED_TOKENS_SELECTORS = (
    (By.ID, "MyWallet_Btn_ShowDetails"),
    (By.XPATH, '//*[@id="MyWallet_Btn_ShowDetails"]'),
    (By.ID, "MyWallet_Btn_ShowDetails_cards"),
)
MYWALLET_SAVED_TOKENS_COLLAPSE = (
    By.ID,
    "MyWallet_Btn_ShowDetailsCards_collapse",
)
MYWALLET_TOKENS_LIST = (By.XPATH, '//div[@class="tokens__list"]')
MYWALLET_TOKEN_CHECKBOX = (
    By.XPATH,
    '//div[@class="tokens__list"]//input[@class="form__checkbox"]',
)
