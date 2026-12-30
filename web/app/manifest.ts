import type {MetadataRoute} from "next";

export default function manifest(): MetadataRoute.Manifest {
    return {
        name: "술고래",
        short_name: "술고래",
        description: "사진 한 장으로 술을 알아보고 가족과 기록하는 캐비넷",
        start_url: "/home",
        display: "standalone",
        background_color: "#F3EEE7",
        theme_color: "#0A0E1C",
        lang: "ko",
        icons: [{src: "/icon.svg", sizes: "any", type: "image/svg+xml", purpose: "any"}],
    };
}
