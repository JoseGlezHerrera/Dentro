package io.github.joseglezherrera.dentro

import android.content.Context
import android.content.Intent
import android.os.Bundle
import androidx.activity.addCallback
import androidx.activity.enableEdgeToEdge
import androidx.core.splashscreen.SplashScreen.Companion.installSplashScreen
import com.getcapacitor.BridgeActivity

/** The pages, in a window of their own. */
class MainActivity : BridgeActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        installSplashScreen()
        registerPlugin(PhonePlugin::class.java)
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        onBackPressedDispatcher.addCallback(this) {
            if (bridge.webView.canGoBack()) {
                bridge.webView.goBack()
            } else {
                isEnabled = false
                onBackPressedDispatcher.onBackPressed()
                isEnabled = true
            }
        }
        if (savedInstanceState == null) follow(intent)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        follow(intent)
    }

    /** Any app can start this one, so what comes in an intent can only choose among the pages that are inside it. */
    private fun follow(intent: Intent) {
        val page = intent.getStringExtra(PAGE) ?: return
        if (page.startsWith("/")) bridge?.webView?.loadUrl(bridge.localUrl + page)
    }

    companion object {
        private const val PAGE = "page"

        fun at(context: Context, page: String): Intent = Intent(context, MainActivity::class.java).putExtra(PAGE, page)
    }
}
