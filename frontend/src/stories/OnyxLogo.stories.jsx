import { OnyxLogo } from "../components/common";

const darkSurface = (Story) => (
  <div className="flex min-h-[220px] items-center justify-center bg-onyx-950 p-10 text-white">
    <Story />
  </div>
);

export default {
  title: "Brand/OnyxLogo",
  component: OnyxLogo,
  decorators: [darkSurface],
  parameters: {
    controls: { expanded: true },
  },
  argTypes: {
    variant: {
      control: "select",
      options: ["default", "mini"],
      description: "Use mini at 24px and below so the split crown collapses to one facet.",
    },
    facet: {
      control: "select",
      options: ["brass", "deep"],
      description: "Deep keeps the crown legible on brass surfaces.",
    },
    className: { control: "text" },
  },
};

export const Default = {
  args: {
    className: "h-24 w-24",
  },
};

export const Mini = {
  args: {
    variant: "mini",
    className: "h-24 w-24",
  },
};

export const DeepFacet = {
  args: {
    facet: "deep",
    className: "h-24 w-24",
  },
};

const SIZES = [
  { size: 16, className: "h-4 w-4", variant: "mini" },
  { size: 24, className: "h-6 w-6", variant: "mini" },
  { size: 32, className: "h-8 w-8", variant: "default" },
  { size: 48, className: "h-12 w-12", variant: "default" },
  { size: 96, className: "h-24 w-24", variant: "default" },
];

export const Sizes = {
  render: () => (
    <div className="flex items-end gap-8">
      {SIZES.map(({ size, className, variant }) => (
        <div key={size} className="flex flex-col items-center gap-3">
          <OnyxLogo variant={variant} className={`${className} text-white`} />
          <span className="font-mono text-[10px] uppercase tracking-[0.18em] text-gray-500">
            {size}px
          </span>
        </div>
      ))}
    </div>
  ),
};

export const Surfaces = {
  render: () => (
    <div className="grid w-full max-w-3xl grid-cols-1 gap-px overflow-hidden border border-gray-800 bg-gray-800 sm:grid-cols-3">
      <div className="flex flex-col items-center gap-4 bg-onyx-950 p-10 text-white">
        <OnyxLogo className="h-16 w-16" />
        <span className="font-mono text-[10px] uppercase tracking-[0.18em] text-gray-500">
          Obsidian
        </span>
      </div>
      <div className="flex flex-col items-center gap-4 bg-[#f4f1ea] p-10 text-[#1b1c1e]">
        <OnyxLogo className="h-16 w-16" />
        <span className="font-mono text-[10px] uppercase tracking-[0.18em] text-[#6d6a61]">
          Bone
        </span>
      </div>
      <div className="flex flex-col items-center gap-4 bg-[#d3a747] p-10 text-[#1b1c1e]">
        <OnyxLogo facet="deep" className="h-16 w-16" />
        <span className="font-mono text-[10px] uppercase tracking-[0.18em] text-[#4a2f1b]">
          Brass
        </span>
      </div>
    </div>
  ),
};
