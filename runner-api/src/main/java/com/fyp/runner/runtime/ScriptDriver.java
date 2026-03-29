package com.fyp.runner.runtime;

import com.fyp.qa.base.UIActionBase;
import org.openqa.selenium.By;
import org.openqa.selenium.WebDriver;

public class ScriptDriver {

  private final WebDriver selenium;
  private final UIActionBase webUI;

  public ScriptDriver(WebDriver selenium, UIActionBase webUI) {
    this.selenium = selenium;
    this.webUI = webUI;
  }

  public String getTitle() { return selenium.getTitle(); }

  public void click(String locator) { webUI.click(parse(locator)); }

  public void sendKeys(String locator, String text) { webUI.sendKeys(parse(locator), text); }

  public void open(String url) {
     webUI.openURL(url); 
  }

  public String getText(String locator) {
    return webUI.getText(parse(locator));
}

  // Parses a locator string and converts it to a Selenium By object.
  private By parse(String locator) {
    locator = locator.trim();
    if (locator.startsWith("css=")) return By.cssSelector(locator.substring(4));
    if (locator.startsWith("xpath=")) return By.xpath(locator.substring(6));
    if (locator.startsWith("id=")) return By.id(locator.substring(3));
    if (locator.startsWith("name=")) return By.name(locator.substring(5));
    return By.xpath(locator);
  }
}
