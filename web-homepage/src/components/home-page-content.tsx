import { ClosingContactSection } from "@/components/sections/closing-contact-section";
import { EcosystemSection } from "@/components/sections/ecosystem-section";
import { HeroSection } from "@/components/sections/hero-section";
import { LiveExperienceSection } from "@/components/sections/live-experience-section";
import { SiteHeader } from "@/components/sections/site-header";
import { TeamSection } from "@/components/sections/team-section";
import { TrustEnterpriseSection } from "@/components/sections/trust-enterprise-section";

export function HomePageContent() {
  return (
    <>
      <SiteHeader />
      <main id="main">
        <HeroSection />
        <EcosystemSection />
        <TeamSection />
        <LiveExperienceSection />
        <TrustEnterpriseSection />
        <ClosingContactSection />
      </main>
    </>
  );
}
