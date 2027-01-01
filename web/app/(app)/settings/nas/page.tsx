"use client";

import {NasSection} from "@/components/settings_photos";
import {PageHeader} from "@/components/ui";
import {useCurrentGroup} from "@/lib/group";

export default function Page() {
    const group = useCurrentGroup()!;
    return (
        <div>
            <PageHeader back="/settings" title="시놀로지 NAS"/>
            <div className="px-5 pb-6"><NasSection group={group}/></div>
        </div>
    );
}
