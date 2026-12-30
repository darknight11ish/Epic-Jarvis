package com.jarvis.client.data

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class MoneySitesTest {
    private fun said(text: String) = MoneySites.refusal(listOf(MoneySites.Bar(text)))

    @Test
    fun bankAndMoneySitesAreRefused() {
        listOf(
            "chase.com", "secure.chase.com/web/auth", "https://www.wellsfargo.com/",
            "onlinebanking.example.co.uk", "mybank.com/login", "usbank.com", "example.bank",
            "paypal.co.uk", "business.hsbc.co.uk", "www.paypal.com:443/signin",
            "pay.google.com", "lakefcu.org", "firstcreditunion.ie", "Not secure mybank.com",
            "My Bank - Sign in", "user@monzo.com/x",
        ).forEach { assertEquals(it, MoneySites.MONEY, said(it)) }
    }

    @Test
    fun ordinarySitesAreNot() {
        listOf(
            "en.wikipedia.org/wiki/Bank", "bbc.co.uk/news/bank-of-england", "purchase.com",
            "foodbank.org.uk", "powerbankreviews.com", "embankment.gov.uk", "wisegeek.com",
            "google.com/search?q=paypal", "chasethesun.org", "scitechdaily.com",
            "Search or type web address", "", "weather for tomorrow",
        ).forEach { assertNull(it, said(it)) }
    }

    @Test
    fun noAddressBarOrTypingInItIsARefusal() {
        assertEquals(MoneySites.CANNOT_TELL, MoneySites.refusal(emptyList()))
        assertEquals(
            MoneySites.CANNOT_TELL,
            MoneySites.refusal(listOf(MoneySites.Bar("exam", typing = true))),
        )
    }

    @Test
    fun aBankAmongSeveralBarsWins() {
        val bars = listOf(MoneySites.Bar("example.com"), MoneySites.Bar("chase.com"))
        assertEquals(MoneySites.MONEY, MoneySites.refusal(bars))
    }

    @Test
    fun barIdsBelongToTheBrowser() {
        assertEquals(listOf("com.android.chrome:id/url_bar"), MoneySites.barIds("com.android.chrome"))
        assertTrue(MoneySites.knownBrowser("org.mozilla.firefox"))
        assertTrue(MoneySites.barIds("com.unknown.browser").isEmpty())
    }
}
