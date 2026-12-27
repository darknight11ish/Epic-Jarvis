package com.jarvis.client

import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.VisualCards
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/** The product list the PC builds (jarvis_products.py) as the phone reads it. */
class ProductCardTest {
    private fun item(url: String, price: String, rating: String) =
        """{"name": "A charger (Amazon.com)", "url": "$url", "site": "example.com", "ad": false,
           "why": "Stays cool", "price": $price, "price_words": "", "rating": $rating,
           "reviews": null, "image": ""}"""

    private fun card(vararg items: String) = JarvisJson.parseToJsonElement(
        """{"type": "products", "title": "best charger", "items": [${items.joinToString()}],
            "note": "n", "next": ["Compare the top two results"], "cloud": ""}""",
    )

    @Test
    fun `a list is read and sorted, unknown prices last`() {
        val got = VisualCards.check(
            card(
                item("https://a.example.com/x?id=1", "null", "4.0"),
                item("https://b.example.org/y", "10", "4.5"),
            ),
        ) as VisualCards.Products
        assertEquals(listOf(10.0, null), VisualCards.sortProducts(got.items, "cheapest").map { it.price })
        assertEquals(listOf(4.5, 4.0), VisualCards.sortProducts(got.items, "best_rated").map { it.rating })
        assertEquals("4.5 of 5", VisualCards.starWords(got.items[1]))
    }

    @Test
    fun `a link that is not https leaves the whole card out`() {
        assertNull(
            VisualCards.check(
                card(item("https://a.example.com/x", "null", "null"), item("http://x.com/", "null", "null")),
            ),
        )
    }
}
