/**
 * The falling snow of the Christmas scene, on one canvas: about one flake per
 * 7000 square pixels, at most 160. At night (the dark colour scheme) the canvas
 * also draws twinkling stars in the upper half. A light flake gets a faint
 * blue-grey edge, so that it shows on a light background.
 *
 * The stylesheet says which scheme is in use with the custom property
 * --OtenyChristmas-night (0 or 1). With prefers-reduced-motion the canvas draws
 * the stars once and no snow.
 */
export class SnowFall {
    constructor(canvas) {
        this.canvas = canvas;
        this.context = canvas.getContext("2d");
        this.frame = 0;
        this.running = false;
        this.seed = 11;
        this.resizeObserver = new ResizeObserver(() => this.resize());
        this.resizeObserver.observe(canvas);
    }

    random() {
        this.seed = (this.seed * 16807) % 2147483647;
        return this.seed / 2147483647;
    }

    get still() {
        return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    }

    resize() {
        const box = this.canvas.getBoundingClientRect();
        const ratio = Math.min(2, window.devicePixelRatio || 1);
        this.width = box.width;
        this.height = box.height;
        this.canvas.width = Math.round(box.width * ratio);
        this.canvas.height = Math.round(box.height * ratio);
        this.context.setTransform(ratio, 0, 0, ratio, 0, 0);
        this.night = getComputedStyle(this.canvas).getPropertyValue("--OtenyChristmas-night").trim() === "1";
        const count = Math.min(160, Math.round((this.width * this.height) / 7000));
        this.flakes = Array.from({ length: count }, () => {
            const radius = 0.8 + this.random() ** 2 * 2.4;
            return {
                x: this.random() * this.width,
                y: this.random() * this.height,
                radius,
                speed: 12 + radius * 15,
                sway: 5 + this.random() * 14,
                phase: this.random() * 6.3,
                pace: 0.4 + this.random() * 0.8,
            };
        });
        this.stars = Array.from({ length: Math.round(this.width / 14) }, () => ({
            x: this.random() * this.width,
            y: this.random() * this.height * 0.5,
            radius: 0.4 + this.random() * 1.1,
            phase: this.random() * 6.3,
            pace: 0.6 + this.random() * 1.6,
        }));
        this.draw(performance.now(), 0);
    }

    draw(time, elapsed) {
        const context = this.context;
        context.clearRect(0, 0, this.width, this.height);
        if (!this.running) {
            return;
        }
        const still = this.still;
        if (this.night) {
            context.fillStyle = "#eaf4ff";
            for (const star of this.stars) {
                context.globalAlpha = still ? 0.7 : 0.45 + 0.45 * Math.sin((time / 1000) * star.pace + star.phase);
                context.beginPath();
                context.arc(star.x, star.y, star.radius, 0, 2 * Math.PI);
                context.fill();
            }
            context.globalAlpha = 1;
        }
        if (still) {
            return;
        }
        for (const flake of this.flakes) {
            flake.y += flake.speed * elapsed;
            flake.phase += flake.pace * elapsed;
            if (flake.y > this.height + 6) {
                flake.y = -6;
                flake.x = this.random() * this.width;
            }
        }
        const xs = this.flakes.map((flake) => flake.x + Math.sin(flake.phase) * flake.sway);
        if (!this.night) {
            context.fillStyle = "rgba(52, 88, 108, 0.14)";
            context.beginPath();
            this.flakes.forEach((flake, i) => {
                context.moveTo(xs[i] + flake.radius + 0.7, flake.y + 0.4);
                context.arc(xs[i], flake.y + 0.4, flake.radius + 0.7, 0, 2 * Math.PI);
            });
            context.fill();
        }
        context.fillStyle = this.night ? "rgba(236, 245, 255, 0.9)" : "#fff";
        context.beginPath();
        this.flakes.forEach((flake, i) => {
            context.moveTo(xs[i] + flake.radius, flake.y);
            context.arc(xs[i], flake.y, flake.radius, 0, 2 * Math.PI);
        });
        context.fill();
    }

    start() {
        this.stop();
        this.running = true;
        if (this.still) {
            this.draw(performance.now(), 0);
            return;
        }
        let last = performance.now();
        const step = (time) => {
            this.draw(time, Math.min(0.05, (time - last) / 1000));
            last = time;
            this.frame = requestAnimationFrame(step);
        };
        this.frame = requestAnimationFrame(step);
    }

    stop() {
        cancelAnimationFrame(this.frame);
        this.frame = 0;
        this.running = false;
        this.draw(performance.now(), 0);
    }

    destroy() {
        cancelAnimationFrame(this.frame);
        this.resizeObserver.disconnect();
    }
}
