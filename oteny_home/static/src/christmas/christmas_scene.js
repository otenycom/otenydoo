import { Component, onMounted, onWillUnmount, useEffect, useRef } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { paintCandles, paintScene } from "./christmas_painting";
import { SnowFall } from "./snow_fall";

/**
 * The Christmas scene of the home screen: the painted crib along the bottom
 * edge, the Advent candles and the falling snow, behind the app icons. It
 * catches no clicks and screen readers skip it, except its switch, which turns
 * the scene off or on for the user's account.
 */
export class ChristmasScene extends Component {
    static template = "oteny_home.ChristmasScene";
    static props = {
        season: Object,
        shown: Boolean,
        onToggle: Function,
    };

    setup() {
        this.layerRefs = [1, 2, 3, 4, 5].map((layer) => useRef(`layer${layer}`));
        this.candlesRef = useRef("candles");
        this.snowRef = useRef("snow");
        onMounted(() => {
            // Set as markup on the svg elements, so that the browser parses it as SVG.
            paintScene(this.props.season).forEach((markup, i) => {
                this.layerRefs[i].el.innerHTML = markup;
            });
            this.candlesRef.el.innerHTML = paintCandles(this.props.season);
            this.fitObserver = new ResizeObserver(() => this.fitLayers());
            this.fitObserver.observe(this.layerRefs[0].el);
            this.snow = new SnowFall(this.snowRef.el);
        });
        useEffect(
            (shown) => {
                if (shown) {
                    this.snow.start();
                } else {
                    this.snow.stop();
                }
            },
            () => [this.props.shown]
        );
        onWillUnmount(() => {
            this.fitObserver.disconnect();
            this.snow.destroy();
        });
    }

    /**
     * The painting is 1200 by 320 units. A screen wider than that shape shows it
     * at the full height of its band, centred, with the landscape running on to
     * both edges; a narrower screen crops its sides and keeps the stable in the
     * middle. Filling the width of a wide screen would cut off its top: the
     * star, the roof and the town.
     */
    fitLayers() {
        const { width, height } = this.layerRefs[0].el.getBoundingClientRect();
        const fit = width / height > 1200 / 320 ? "meet" : "slice";
        for (const ref of this.layerRefs) {
            ref.el.setAttribute("preserveAspectRatio", `xMidYMax ${fit}`);
        }
    }

    get switchTitle() {
        return this.props.shown ? _t("Hide the Christmas scene") : _t("Show the Christmas scene");
    }
}
