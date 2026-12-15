package com.example

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Hub
import androidx.compose.material.icons.filled.Shield
import androidx.compose.material.icons.filled.Memory
import androidx.compose.material.icons.filled.VerifiedUser
import androidx.compose.material.icons.outlined.Hub
import androidx.compose.material.icons.outlined.Shield
import androidx.compose.material.icons.outlined.Memory
import androidx.compose.material.icons.outlined.VerifiedUser
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.NavigationRail
import androidx.compose.material3.NavigationRailItem
import androidx.compose.material3.NavigationRailItemDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import com.example.proof.ReceiptStore
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.ui.platform.LocalContext
import androidx.navigation.NavDestination.Companion.hasRoute
import androidx.navigation.NavGraph.Companion.findStartDestination
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import com.example.ui.StudioViewModel
import com.example.ui.screens.ComputeScreen
import com.example.ui.screens.CertifyScreen
import com.example.ui.screens.FrontierScreen
import com.example.ui.screens.ReceiptsScreen
import com.example.ui.screens.ScaleScreen
import com.example.ui.theme.SharkByteStudioTheme
import com.example.ui.theme.SharkColors
import kotlinx.serialization.Serializable

@Serializable
data object ComputeRoute

@Serializable
data object FrontierRoute

@Serializable
data object CertifyRoute

@Serializable
data object ReceiptsRoute

private data class NavTabItem(
    val route: Any,
    val labelRes: Int,
    val selectedIcon: ImageVector,
    val unselectedIcon: ImageVector,
    val testTag: String
)

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge(
            statusBarStyle = SystemBarStyle.dark(Color.Transparent.toArgb()),
            navigationBarStyle = SystemBarStyle.dark(Color.Transparent.toArgb())
        )
        setContent {
            SharkByteStudioTheme {
                SharkByteApp()
            }
        }
    }
}

@Composable
fun SharkByteApp(studioViewModel: StudioViewModel = viewModel()) {
    val appContext = LocalContext.current.applicationContext
    LaunchedEffect(studioViewModel) {
        studioViewModel.attachStore(ReceiptStore(java.io.File(appContext.filesDir, "receipts")))
    }
    val navController = rememberNavController()
    val uiState by studioViewModel.uiState.collectAsStateWithLifecycle()
    val navBackStackEntry by navController.currentBackStackEntryAsState()
    val currentDestination = navBackStackEntry?.destination

    val tabs = listOf(
        NavTabItem(ComputeRoute, R.string.tab_studio, Icons.Filled.Memory, Icons.Outlined.Memory, "nav_compute"),
        NavTabItem(FrontierRoute, R.string.tab_frontier, Icons.Filled.Hub, Icons.Outlined.Hub, "nav_frontier"),
        NavTabItem(CertifyRoute, R.string.tab_certify, Icons.Filled.Shield, Icons.Outlined.Shield, "nav_certify"),
        NavTabItem(ReceiptsRoute, R.string.tab_evidence, Icons.Filled.VerifiedUser, Icons.Outlined.VerifiedUser, "nav_evidence")
    )

    fun navigateTo(route: Any) {
        navController.navigate(route) {
            popUpTo(navController.graph.findStartDestination().id) {
                saveState = true
            }
            launchSingleTop = true
            restoreState = true
        }
    }

    BoxWithConstraints(
        modifier = Modifier
            .fillMaxSize()
            .background(SharkColors.Canvas)
    ) {
        val useRail = maxWidth >= 600.dp

        Scaffold(
            modifier = Modifier.fillMaxSize(),
            containerColor = SharkColors.Canvas,
            contentWindowInsets = WindowInsets.safeDrawing,
            bottomBar = {
                if (!useRail) {
                    NavigationBar(
                        containerColor = SharkColors.Panel,
                        tonalElevation = 0.dp
                    ) {
                        tabs.forEach { tab ->
                            val selected = currentDestination?.hasRoute(tab.route::class) == true
                            NavigationBarItem(
                                selected = selected,
                                onClick = { navigateTo(tab.route) },
                                modifier = Modifier.testTag(tab.testTag),
                                icon = {
                                    Icon(
                                        imageVector = if (selected) tab.selectedIcon else tab.unselectedIcon,
                                        contentDescription = stringResource(tab.labelRes)
                                    )
                                },
                                label = {
                                    Text(
                                        text = stringResource(tab.labelRes),
                                        style = MaterialTheme.typography.labelSmall
                                    )
                                },
                                colors = NavigationBarItemDefaults.colors(
                                    selectedIconColor = SharkColors.OnLime,
                                    selectedTextColor = SharkColors.Lime,
                                    indicatorColor = SharkColors.Lime,
                                    unselectedIconColor = SharkColors.TextMuted,
                                    unselectedTextColor = SharkColors.TextMuted
                                )
                            )
                        }
                    }
                }
            }
        ) { innerPadding ->
            Row(
                modifier = Modifier
                    .fillMaxSize()
                    .padding(innerPadding)
            ) {
                if (useRail) {
                    NavigationRail(
                        containerColor = SharkColors.Panel
                    ) {
                        tabs.forEach { tab ->
                            val selected = currentDestination?.hasRoute(tab.route::class) == true
                            NavigationRailItem(
                                selected = selected,
                                onClick = { navigateTo(tab.route) },
                                modifier = Modifier.testTag(tab.testTag),
                                icon = {
                                    Icon(
                                        imageVector = if (selected) tab.selectedIcon else tab.unselectedIcon,
                                        contentDescription = stringResource(tab.labelRes)
                                    )
                                },
                                label = {
                                    Text(
                                        text = stringResource(tab.labelRes),
                                        style = MaterialTheme.typography.labelSmall
                                    )
                                },
                                colors = NavigationRailItemDefaults.colors(
                                    selectedIconColor = SharkColors.OnLime,
                                    selectedTextColor = SharkColors.Lime,
                                    indicatorColor = SharkColors.Lime,
                                    unselectedIconColor = SharkColors.TextMuted,
                                    unselectedTextColor = SharkColors.TextMuted
                                )
                            )
                        }
                    }
                }

                NavHost(
                    navController = navController,
                    startDestination = ComputeRoute,
                    modifier = Modifier.weight(1f)
                ) {
                    composable<ComputeRoute> {
                        ComputeScreen(
                            uiState = uiState,
                            onSelectMode = studioViewModel::selectMode,
                            onLoadExample = studioViewModel::loadExample,
                            onSourceChange = studioViewModel::updateSourceCode,
                            onSupportCapChange = studioViewModel::updateSparseSupportCap,
                            onRun = studioViewModel::runCompute,
                            onSelectResultTab = studioViewModel::selectResultTab,
                            onNoiseRateChange = studioViewModel::updatePhaseFlipRate,
                            onOpenReceipts = { navigateTo(ReceiptsRoute) }
                        )
                    }
                    composable<FrontierRoute> {
                        FrontierScreen(
                            uiState = uiState,
                            onSelectPreset = studioViewModel::selectFrontierPreset,
                            onSourceChange = studioViewModel::updateFrontierSource,
                            onSelectBudget = studioViewModel::selectFrontierBudget,
                            onRun = studioViewModel::runFrontier,
                            onCancel = studioViewModel::cancelFrontier,
                            onOpenEvidence = { navigateTo(ReceiptsRoute) },
                            onRunBenchmark = studioViewModel::runFrontierBenchmark,
                            factored = {
                                ScaleScreen(
                                    uiState = uiState,
                                    onSelectBits = studioViewModel::selectScaleBits,
                                    onToggleCrossCheck = studioViewModel::setScaleCrossCheck,
                                    onRun = studioViewModel::runScale,
                                    onCancel = studioViewModel::cancelScale,
                                    onOpenReceipts = { navigateTo(ReceiptsRoute) }
                                )
                            }
                        )
                    }
                    composable<CertifyRoute> {
                        CertifyScreen(uiState = uiState, onOpenEvidence = { navigateTo(ReceiptsRoute) })
                    }
                    composable<ReceiptsRoute> {
                        ReceiptsScreen(
                            uiState = uiState,
                            onSelectReceipt = studioViewModel::selectReceipt,
                            onEditReceiptJson = studioViewModel::updateEditableReceiptJson,
                            onVerifyReceipt = studioViewModel::verifyCurrentReceipt,
                            onSimulateTamper = studioViewModel::simulateReceiptTamper,
                            onDeleteReceipt = studioViewModel::deleteReceipt
                        )
                    }
                }
            }
        }
    }
}
