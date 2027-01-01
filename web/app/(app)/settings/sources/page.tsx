"use client";

import {SourcesSection} from "@/components/settings_photos";
import {PageHeader} from "@/components/ui";
import {useCurrentGroup} from "@/lib/group";

export default function Page() {
    const group = useCurrentGroup()!;
    return (
        <div>
            <PageHeader back="/settings" title="사진 모음"/>
            <div className="px-5 pb-6"><SourcesSection group={group}/></div>
        </div>
    );
}
