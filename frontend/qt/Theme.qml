pragma Singleton
import QtQuick

QtObject {
    id: tokens
    // Shared light/dark switch owned by window.py (`appearance` context property, not persisted).
    readonly property bool dark: typeof appearance === "undefined" || appearance === null ? true : appearance.dark

    // Typography families & unified size scale
    readonly property string fontBody: "Segoe UI"
    readonly property string fontDisplay: "Bahnschrift"
    readonly property string fontMono: "Consolas"

    // Reserved for compact metadata in fixed-size cells.
    readonly property int text2xs: 10
    readonly property int textXs: 11
    readonly property int textSm: 12
    readonly property int textMd: 13
    readonly property int textLg: 16
    readonly property int textXl: 20

    // Unified corner radius scale
    readonly property real radiusXs: 4
    readonly property real radiusSm: 6
    readonly property real radiusMd: 8
    readonly property real radiusLg: 12

    // Surfaces (dark tactical console / light field sheet)
    readonly property color bgCanvas: dark ? "#0d141a" : "#e9edf1"
    readonly property color bgHeader: dark ? "#121b23" : "#fbfcfd"
    readonly property color bgSurface: dark ? "#16212b" : "#ffffff"
    readonly property color bgSubtle: dark ? "#1c2a36" : "#f1f4f7"
    readonly property color bgElevated: dark ? "#223341" : "#e6ebf0"
    readonly property color bgHover: dark ? "#283c4c" : "#dde4ea"
    readonly property color bgTrack: dark ? "#101820" : "#f4f6f8"
    readonly property color bgFooter: dark ? "#0f171e" : "#f6f8fa"
    readonly property color bgStage: dark ? "#090e13" : "#d5dce3"
    readonly property color bgShadow: dark ? "#6604080c" : "#2e1b2a38"
    readonly property color scrim: dark ? "#99060b10" : "#661b2633"

    // Borders
    readonly property color border: dark ? "#263847" : "#d2dae2"
    readonly property color borderSoft: dark ? "#1d2c38" : "#e3e8ed"
    readonly property color borderStrong: dark ? "#3b5468" : "#aebccb"

    // Typography inks
    readonly property color ink: dark ? "#edf3f7" : "#17212b"
    readonly property color inkSecondary: dark ? "#a7bdcd" : "#475a6b"
    readonly property color inkMuted: dark ? "#92a9ba" : "#516475"
    readonly property color keycapBg: dark ? "#121c24" : "#f1f4f7"
    readonly property color keycapBorder: dark ? "#2d4152" : "#c6d0da"

    // Neutral actions. Amber is reserved for selection and focus.
    readonly property color primaryBg: dark ? "#e6eff6" : "#17212b"
    readonly property color primaryHover: dark ? "#ffffff" : "#263544"
    readonly property color primaryBorder: dark ? "#c6d6e1" : "#101820"
    readonly property color primaryInk: dark ? "#0f171e" : "#ffffff"
    readonly property color primaryDisabledBg: dark ? "#1c2934" : "#edf1f4"
    readonly property color primaryDisabledBorder: dark ? "#394854" : "#cdd6dd"
    readonly property color primaryDisabledText: dark ? "#94a6b3" : "#627280"
    readonly property color primaryKeyBg: dark ? "#16000000" : "#1affffff"
    readonly property color primaryKeyBorder: dark ? "#36000000" : "#40ffffff"
    readonly property color dangerKeyBg: "#28000000"
    readonly property color dangerKeyBorder: "#40ffffff"
    readonly property color inkOnDark: "#ffffff"
    readonly property color dangerInk: inkOnDark
    readonly property color dangerText: dark ? "#ff8992" : "#af2635"
    readonly property color layerActive: dark ? "#314655" : "#d7e0e8"

    readonly property color accent: dark ? "#f0b03c" : "#e9a426"
    readonly property color accentSoft: dark ? "#2e2412" : "#fbf0d9"
    readonly property color accentBorder: dark ? "#7a5a22" : "#e2b45e"
    readonly property color inkOnAccent: "#1d1405"
    readonly property color selection: dark ? "#ffc94d" : "#885304"

    // Fixed broadcast palette, independent of the console theme.
    readonly property color bgAudience: "#000000"
    readonly property color audienceSideA: "#4ca6e0"
    readonly property color audienceSideB: "#fa8290"
    readonly property color audienceReplayAccent: "#c49bff"
    readonly property color audienceReplayBorder: "#5c4590"
    readonly property color audienceWhatIfAccent: "#e879f9"
    readonly property color audienceWhatIfBorder: "#703382"
    readonly property color audienceTextPrimary: canvasGlassInk
    readonly property color audienceTextSecondary: canvasGlassInkSecondary

    // Side A (Blue) & Side B (Crimson)
    readonly property color sideA: dark ? audienceSideA : "#1c6094"
    readonly property color sideASoft: dark ? "#173145" : "#e2eff9"
    readonly property color sideABorder: dark ? "#336c94" : "#9cc5e5"

    readonly property color sideB: dark ? audienceSideB : "#ae283e"
    readonly property color sideBSoft: dark ? "#3a1c22" : "#fbe6e9"
    readonly property color sideBBorder: dark ? "#8c3d47" : "#eaa3ac"

    // Canvas controls always sit on dark glass, even over a light board.
    readonly property color canvasGlass: "#ee111b23"
    readonly property color canvasGlassHover: "#f5314352"
    readonly property color canvasGlassSubtle: "#f522323e"
    readonly property color canvasGlassBorder: "#857fa8c2"
    readonly property color canvasGlassInk: "#f4f8fb"
    readonly property color canvasGlassInkSecondary: "#c0d1de"
    readonly property color canvasGlassInkMuted: "#99b0c2"
    readonly property color canvasGlassDivider: "#4d92aec4"

    // Fixed on-air ink and controls, independent of the operator theme.
    readonly property color telestrationRed: "#ff424e"
    readonly property color telestrationAmber: "#ffca36"
    readonly property color telestrationCyan: "#42e7ff"
    readonly property color telestrationWhite: "#ffffff"
    readonly property color telestrationOutline: "#cd101620"
    readonly property color telestrationDockBorder: "#8599afc2"
    readonly property color telestrationSwatchBorder: "#eef5faff"
    function inkColor(key) {
        return key === "cyan" ? telestrationCyan : key === "amber" ? telestrationAmber
             : key === "white" ? telestrationWhite : telestrationRed
    }
    readonly property color canvasShadow: "#6604080c"
    readonly property color canvasRecovery: "#f9a8d4"
    readonly property color canvasDanger: "#ffa2aa"
    readonly property color canvasWarning: "#ff995c"
    readonly property color canvasSelectionSoft: "#392d16"
    readonly property color overlayOutline: "#090e13"
    readonly property color overlayHalo: "#e6090e13"
    readonly property color overlayTarget: "#36d399"
    readonly property color overlayNeedsWork: canvasWarning
    readonly property color overlayNeedsWorkBorder: "#ff9150"
    readonly property color badgeDropBorder: overlayTarget
    readonly property color badgeNeedsWorkBorder: overlayNeedsWorkBorder
    readonly property color catalogDropAccent: overlayTarget
    readonly property color catalogDropBorder: "#101922"
    readonly property color sideChipInk: dark ? overlayOutline : inkOnDark
    readonly property color facingFill: canvasGlass
    readonly property color facingInk: canvasGlassInk
    readonly property color facingSelectedFill: overlaySelection
    readonly property color facingSelectedInk: inkOnAccent
    readonly property color movePreviewFill: "#55e6eff6"
    readonly property color movePreviewLine: "#bcd4e4"
    readonly property color movePreviewFront: inkOnDark

    // On-video unit badges stay dark in both themes for contrast over the bright table.
    readonly property color badgeInk: "#edf3f7"
    readonly property color badgeQuietInk: "#94a9ba"
    readonly property color badgeFill: "#e6101922"
    readonly property color badgeTerrainFill: "#cc101922"
    readonly property color badgeSelectedFill: "#f2241c0c"
    readonly property color badgeDropFill: "#f2133024"
    readonly property color badgeNeedsWorkFill: "#ea2a1a10"
    readonly property color badgeBorder: "#6692aec4"
    readonly property color overlaySelection: "#ffc94d"

    // Semantic workflow mode tokens
    readonly property color modeLive: dark ? "#36d399" : "#0d734d"
    readonly property color modeLiveDot: "#18b87e"
    readonly property color modeLiveSoft: dark ? "#123026" : "#e0f4eb"
    readonly property color modeLiveBorder: dark ? "#24644d" : "#97d5ba"

    readonly property color modeWhatIf: dark ? audienceWhatIfAccent : "#9621a7"
    readonly property color modeWhatIfDot: dark ? "#d946ef" : "#c026d3"
    readonly property color modeWhatIfSoft: dark ? "#2e1736" : "#f9e8fc"
    readonly property color modeWhatIfBorder: dark ? audienceWhatIfBorder : "#df9ee8"

    // Replay uses violet to keep amber exclusive to selection and focus.
    readonly property color modeReplay: dark ? audienceReplayAccent : "#7444d0"
    readonly property color modeReplayDot: dark ? "#a979f2" : "#8656e0"
    readonly property color modeReplaySoft: dark ? "#251b38" : "#efe8fd"
    readonly property color modeReplayBorder: dark ? audienceReplayBorder : "#c5b1f2"

    readonly property color modeRecovery: dark ? "#f472b6" : "#be185d"
    readonly property color modeRecoveryDot: dark ? "#ec4899" : "#db2777"
    readonly property color modeRecoverySoft: dark ? "#331829" : "#fce7f3"
    readonly property color modeRecoveryBorder: dark ? "#7a2e58" : "#f0a3ca"

    readonly property color modeRecalibrate: dark ? "#94a3b8" : "#475569"
    readonly property color modeRecalibrateDot: dark ? "#cbd5e1" : "#64748b"
    readonly property color modeRecalibrateSoft: dark ? "#1b2430" : "#eef2f6"
    readonly property color modeRecalibrateBorder: dark ? "#475569" : "#b6c2cf"

    readonly property color modeTerrain: dark ? "#a3c85c" : "#55741d"
    readonly property color modeTerrainDot: dark ? "#8db643" : "#6b8f28"
    readonly property color modeTerrainSoft: dark ? "#202b14" : "#edf4df"
    readonly property color modeTerrainBorder: dark ? "#4f6928" : "#b4cc85"

    // Status tokens (warning is orange so it stays distinct from the amber selection)
    readonly property color success: dark ? "#36d399" : "#0d734d"
    readonly property color successSoft: dark ? "#123026" : "#e0f4eb"
    readonly property color successBorder: dark ? "#24644d" : "#97d5ba"

    readonly property color warning: dark ? "#ff9150" : "#a34108"
    readonly property color warningSoft: dark ? "#341f12" : "#fdeee3"
    readonly property color warningBorder: dark ? "#7c4626" : "#efb88f"

    readonly property color danger: dark ? "#bf3442" : "#bb3240"
    readonly property color dangerHover: dark ? "#c23542" : "#b52f3b"
    readonly property color dangerSoft: dark ? "#33181c" : "#fbe7e9"
    readonly property color dangerBorder: dark ? "#7a3038" : "#eaa0a7"

    function modeStyle(key, toolbar = false) {
        switch (key) {
        case "what_if":
            return { text: "WHAT-IF", title: "What-if", subtitle: "Tactical sandbox",
                     ink: modeWhatIf, dot: modeWhatIfDot, fill: modeWhatIfSoft, border: modeWhatIfBorder }
        case "replay":
            return { text: "REPLAY", title: "Replay", subtitle: "Historical board",
                     ink: modeReplay, dot: modeReplayDot, fill: modeReplaySoft, border: modeReplayBorder }
        case "recovery":
            return { text: "RECOVERY", title: "Recovery", subtitle: "Scoped unit recovery",
                     ink: modeRecovery, dot: modeRecoveryDot, fill: modeRecoverySoft, border: modeRecoveryBorder }
        case "recalibrate":
            return { text: "RECALIBRATE", title: "Recalibrate", subtitle: "Board corner alignment",
                     ink: modeRecalibrate, dot: modeRecalibrateDot, fill: modeRecalibrateSoft, border: modeRecalibrateBorder }
        }
        if (toolbar)
            return { ink: inkSecondary, dot: inkMuted, fill: bgSurface, border: tokens.border }
        switch (key) {
        case "table":
            return { text: "TABLE SETUP", title: "Table setup", subtitle: "Frame the battlefield",
                     ink: inkSecondary, dot: inkMuted, fill: bgTrack, border: borderStrong }
        case "terrain":
            return { text: "TERRAIN", title: "Terrain", subtitle: "Terrain editor",
                     ink: modeTerrain, dot: modeTerrainDot, fill: modeTerrainSoft, border: modeTerrainBorder }
        case "register":
            return { text: "REGISTER", title: "Unit registration", subtitle: "Build the starting board",
                     ink: ink, dot: inkSecondary, fill: bgElevated, border: borderStrong }
        default:
            return { text: key === "debug" ? "DEBUG" : "LIVE", title: "Live",
                     subtitle: key === "debug" ? "Paused snapshot" : "Match console",
                     ink: modeLive, dot: modeLiveDot, fill: modeLiveSoft, border: modeLiveBorder }
        }
    }
}
