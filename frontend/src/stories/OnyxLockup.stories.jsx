import { OnyxLockup } from "../components/common";

const darkSurface = (Story) => (
  <div className="flex min-h-[240px] items-center justify-center bg-onyx-950 p-10 text-white">
    <Story />
  </div>
);

export default {
  title: "Brand/OnyxLockup",
  component: OnyxLockup,
  decorators: [darkSurface],
  parameters: {
    controls: { expanded: true },
  },
  argTypes: {
    size: { control: { type: "range", min: 20, max: 120, step: 2 } },
    tagline: { control: "text" },
    variant: {
      control: "select",
      options: ["default", "mini"],
      description: "Leave unset to let size choose: mini at 24px and below, default above.",
    },
    facet: {
      control: "select",
      options: ["brass", "deep"],
    },
    className: { control: "text" },
    taglineClassName: { control: "text" },
  },
};

export const Default = {
  args: {
    size: 72,
  },
};

export const Hero = {
  args: {
    size: 104,
  },
};

export const Navigation = {
  args: {
    size: 44,
    tagline: false,
  },
};

export const Footer = {
  args: {
    size: 28,
    tagline: false,
  },
};

export const TaglineVariants = {
  render: () => (
    <div className="flex flex-col gap-10">
      <OnyxLockup size={72} />
      <OnyxLockup size={72} tagline="Evidence, not noise" />
      <OnyxLockup size={72} tagline={false} />
    </div>
  ),
};

export const Surfaces = {
  render: () => (
    <div className="grid w-full max-w-4xl grid-cols-1 gap-px overflow-hidden border border-gray-800 bg-gray-800">
      <div className="flex items-center justify-center bg-onyx-950 p-12 text-white">
        <OnyxLockup size={64} taglineClassName="text-gray-500" />
      </div>
      <div className="flex items-center justify-center bg-[#f4f1ea] p-12 text-[#1b1c1e]">
        <OnyxLockup size={64} taglineClassName="text-[#6d6a61]" />
      </div>
      <div className="flex items-center justify-center bg-[#d3a747] p-12 text-[#1b1c1e]">
        <OnyxLockup size={64} facet="deep" taglineClassName="text-[#4a2f1b]" />
      </div>
    </div>
  ),
};
