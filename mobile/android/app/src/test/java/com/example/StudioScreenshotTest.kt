package com.example

import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.onRoot
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.onAllNodesWithTag
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.performScrollToIndex
import androidx.compose.ui.test.hasTestTag
import androidx.compose.ui.test.performScrollToNode
import androidx.compose.ui.test.performScrollTo
import com.github.takahirom.roborazzi.captureRoboImage
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

/**
 * Renders the real app on the JVM at a narrow phone size (360dp wide, the width where the
 * mode/example/result rows used to clip) and writes PNGs to app/build/outputs/roborazzi/.
 * Run: ./gradlew :app:testDebugUnitTest --tests com.example.StudioScreenshotTest
 */
@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [35], qualifiers = "w360dp-h800dp-xxhdpi")
class StudioScreenshotTest {

    @get:Rule
    val compose = createAndroidComposeRule<MainActivity>()

    private fun shot(name: String) {
        compose.waitForIdle()
        compose.onRoot().captureRoboImage("build/outputs/roborazzi/$name.png")
    }

    @Test
    fun computeFlow() {
        shot("01_compute_initial")

        // Run, then the screen should auto-scroll to the result card.
        compose.onNodeWithTag("run_compute_button").performClick()
        compose.waitUntil(timeoutMillis = 15_000) {
            compose.onAllNodesWithTag("compute_result_text").fetchSemanticsNodes().isNotEmpty()
        }
        compose.mainClock.advanceTimeBy(1_500)
        shot("02_compute_after_run")

        compose.onNodeWithTag("result_tab_artifact").performClick()
        shot("03_result_tab_qasm")

        compose.onNodeWithTag("result_tab_receipt").performClick()
        shot("04_result_tab_receipt")
    }

    @Test
    fun modesAndExamples() {
        compose.onNodeWithTag("mode_chip_classical").performClick()
        shot("05_mode_classical")
        compose.onNodeWithTag("mode_chip_hybrid").performClick()
        shot("06_mode_hybrid")
        compose.onNodeWithTag("mode_row").performScrollToNode(hasTestTag("mode_chip_frontier"))
        shot("06b_mode_row_scrolled")
        compose.onNodeWithTag("mode_chip_frontier").performClick()
        shot("07_mode_frontier")
    }

    @Test
    fun otherScreens() {
        compose.onNodeWithTag("nav_certify").performClick()
        shot("08_certify")
        compose.onNodeWithTag("nav_evidence").performClick()
        shot("09_evidence")
    }

    @Test
    fun frontierLab() {
        compose.onNodeWithTag("nav_frontier").performClick()
        shot("16_frontier_idle")
        compose.onNodeWithTag("frontier_preset_brick50").performClick()
        compose.onNodeWithTag("frontier_run").performClick()
        compose.waitUntil(timeoutMillis = 120_000) {
            compose.onAllNodesWithTag("frontier_result").fetchSemanticsNodes().isNotEmpty()
        }
        compose.mainClock.advanceTimeBy(2_000)
        compose.onNodeWithTag("frontier_result").performScrollTo()
        shot("17_frontier_result")
        compose.onNodeWithTag("frontier_list").performScrollToIndex(0)
        compose.waitForIdle()
        compose.onNodeWithTag("frontier_presets").performScrollToNode(hasTestTag("frontier_preset_adv30"))
        compose.onNodeWithTag("frontier_preset_adv30").performClick()
        compose.onNodeWithTag("frontier_run").performClick()
        compose.waitUntil(timeoutMillis = 180_000) {
            compose.onAllNodesWithText("BUDGET EXHAUSTED", substring = true, useUnmergedTree = true).fetchSemanticsNodes().isNotEmpty()
        }
        compose.onNodeWithTag("frontier_result").performScrollTo()
        shot("18_frontier_budget_stop")
        compose.onNodeWithTag("nav_certify").performClick()
        shot("19_certify_frontier")
        compose.onNodeWithTag("nav_frontier").performClick()
        compose.onNodeWithTag("frontier_tab_1").performClick()
        shot("20_frontier_factored")
    }

    @Test
    fun benchmarkRunCanBeDownloadedAsOneBundle() {
        compose.onNodeWithTag("nav_frontier").performClick()
        compose.onNodeWithTag("frontier_list").performScrollToNode(hasTestTag("frontier_benchmark_run"))
        compose.onNodeWithTag("frontier_benchmark_run").performClick()
        compose.waitUntil(timeoutMillis = 600_000) {
            compose.onAllNodesWithTag("frontier_bench_proof_download").fetchSemanticsNodes().isNotEmpty()
        }
        compose.onNodeWithText("Download all 27", substring = true, useUnmergedTree = true).assertExists()
        compose.onNodeWithTag("frontier_bench_proof_download").performScrollTo()
        shot("21_frontier_benchmark_done")
    }

    @Test
    fun scaleLab() {
        compose.onNodeWithTag("nav_frontier").performClick()
        compose.onNodeWithTag("frontier_tab_1").performClick()
        shot("10_scale_idle")
        compose.onNodeWithTag("scale_preset_20").performClick()
        compose.onNodeWithTag("scale_run_button").performClick()
        compose.waitUntil(timeoutMillis = 60_000) {
            compose.onAllNodesWithTag("scale_result_count").fetchSemanticsNodes().isNotEmpty()
        }
        compose.mainClock.advanceTimeBy(2_000)
        shot("11_scale_result_1m_crosscheck")
        compose.onNodeWithTag("scale_list").performScrollToIndex(0)
        compose.waitForIdle()
        compose.onNodeWithTag("scale_preset_32").performClick()
        compose.onNodeWithTag("scale_run_button").performClick()
        compose.waitUntil(timeoutMillis = 180_000) {
            compose.onAllNodesWithText("4,294,967,296", useUnmergedTree = true).fetchSemanticsNodes().size >= 2
        }
        compose.mainClock.advanceTimeBy(2_000)
        shot("12_scale_result_4b")
        compose.onNodeWithTag("scale_result_card").performScrollTo()
        shot("13_scale_result_detail")
        compose.onNodeWithTag("scale_proof_download").performScrollTo()
        shot("14_scale_proof_buttons")
        compose.onNodeWithTag("nav_evidence").performClick()
        compose.waitForIdle()
        shot("15_receipts_proof_card")
    }
}
