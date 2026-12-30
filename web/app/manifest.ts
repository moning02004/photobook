import type {MetadataRoute} from "next";

export default function manifest(): MetadataRoute.Manifest {
    return {
        name: "포토북",
        short_name: "포토북",
        description: "NAS 사진에서 AI 가 베스트를 골라 만드는 가족 포토북",
        start_url: "/home",
        display: "standalone",
        background_color: "#F3EEE7",
        theme_color: "#0A0E1C",
        lang: "ko",
        icons: [{src: "/icon.svg", sizes: "any", type: "image/svg+xml", purpose: "any"}],
    };
}
