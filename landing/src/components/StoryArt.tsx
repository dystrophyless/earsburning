// Small spot illustrations share the detective’s ink outline and paper colours.
export function StoryArt({ scene }: { scene: "find" | "check" | "reply" }) {
  return (
    <svg className="story-art" viewBox="0 0 180 110" fill="none" stroke="#34170E" strokeWidth="3.5" strokeLinejoin="round" strokeLinecap="round" aria-hidden="true">
      {scene === "find" && <>
        <path fill="#D8C5B9" d="M14 52C-4 28 38 9 66 23C94 34 75 63 45 61L27 74L30 60Q20 59 14 52Z" />
        <path fill="#FFF1DD" d="M111 37C107 15 138 6 158 19C179 33 165 51 153 52L157 65L137 54C124 55 114 49 111 37Z" />
        <path fill="white" d="M46 63C47 29 115 21 132 52C144 77 115 91 85 88L62 101L67 85Q47 79 46 63Z" />
        <g stroke="none" fill="#FF360B"><circle cx="71" cy="62" r="5"/><circle cx="90" cy="60" r="5"/><circle cx="109" cy="58" r="5"/></g>
        <path stroke="#FF360B" strokeWidth="5" d="M86 18L83 7M97 19L101 10"/>
      </>}
      {scene === "check" && <>
        <g transform="rotate(-9 84 54)">
          <rect x="41" y="12" width="74" height="87" rx="8" fill="#FFF1DD" />
          <path d="M76 36H99M76 55H99M76 74H92"/>
          <path stroke="#FF360B" strokeWidth="5" d="M53 33L58 38L66 29M53 52L58 57L66 48"/>
          <rect x="54" y="69" width="10" height="10" rx="2" fill="white"/>
        </g>
        <path strokeWidth="14" d="M130 74L151 95"/><path stroke="#FF360B" strokeWidth="8" d="M130 74L151 95"/>
        <circle fill="#DCD8F0" cx="117" cy="57" r="24"/><path d="M103 55Q105 46 113 44" stroke="white" strokeWidth="6"/>
      </>}
      {scene === "reply" && <>
        <path fill="white" d="M28 26Q25 20 40 20H133Q144 20 144 32V71Q144 82 132 82H78L54 99L57 82H40Q28 82 28 70Z"/>
        <path d="M45 40H95M45 55H80M45 68H64" />
        <path d="M86 72L93 52L138 8Q145 2 153 11Q160 18 154 24L107 68Z" fill="#FF360B"/>
        <path d="M86 72L93 52L107 68Z" fill="#FFF1DD"/><path d="M130 16L146 32M87 71L91 67"/>
        <path stroke="#FF360B" strokeWidth="5" d="M15 20L7 14M21 11L18 4"/>
      </>}
    </svg>
  );
}
