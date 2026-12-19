export function Wizard() {
 return <svg viewBox="0 0 128 128" aria-hidden="true" xmlns="http://www.w3.org/2000/svg">
 <defs>
  <linearGradient id="cloak" x2=".7" y2="1"><stop stopColor="#538dff"/><stop offset=".55" stopColor="#2840ae"/><stop offset="1" stopColor="#141745"/></linearGradient>
  <linearGradient id="snow" x2=".2" y2="1"><stop stopColor="white"/><stop offset=".55" stopColor="#f6faff"/><stop offset="1" stopColor="#a1bcea"/></linearGradient>
  <radialGradient id="gem"><stop stopColor="white"/><stop offset=".47" stopColor="#87fff9"/><stop offset="1" stopColor="#23a2fd"/></radialGradient>
  <path id="star" d="M0 -6 Q1 -1 5 0 Q1 1 0 6 Q-1 1 -5 0 Q-1 -1 0 -6" fill="#ffdd74" stroke="none"/>
 </defs>
 <g stroke="#131841" strokeWidth="2.4" strokeLinejoin="round" strokeLinecap="round">
  <path fill="url(#cloak)" d="M42 67Q20 75 16 99L27 102L19 113Q48 126 92 113L86 97L101 93Q94 68 68 67Z"/>
  <path fill="none" stroke="#ffcf61" d="M24 111Q56 121 86 111M57 98V115"/>
  <use href="#star" x="37" y="104"/><use href="#star" x="74" y="107"/>
  <path fill="url(#snow)" d="M26 48Q16 63 21 76L16 80Q20 86 31 84Q32 93 45 96L43 100Q55 108 70 97L68 94Q85 92 86 82L94 80L88 72Q93 53 81 44Z"/>
  <rect x="28" y="40" width="55" height="37" rx="17" fill="#ffc09a"/>
  <path fill="#fc8e85" stroke="none" d="M32 65a6 3 0 1 0 12 0a6 3 0 1 0-12 0M67 65a6 3 0 1 0 12 0a6 3 0 1 0-12 0"/>
  <g className="eyes" fill="#17224e"><ellipse cx="43" cy="60" rx="3.6" ry="5"/><ellipse cx="68" cy="60" rx="3.6" ry="5"/><g stroke="none" fill="white"><circle cx="44" cy="58" r="1.8"/><circle cx="69" cy="58" r="1.8"/></g></g>
  <path stroke="white" strokeWidth="4" d="M36 54Q41 49 47 52M64 52Q70 49 75 54" fill="none"/>
  <path className="mouth" fill="#ae4055" d="M48 73Q55 87 63 73Z"/>
  <path fill="white" stroke="#b4c9ed" strokeWidth="1" d="M56 69Q43 60 34 73L29 72Q38 86 56 74Q73 85 82 72L76 73Q68 60 56 69"/>
  <ellipse cx="56" cy="67" rx="7" ry="5" fill="#ffa079" stroke="none"/>
  <path fill="url(#cloak)" d="M22 41Q35 11 66 6Q80 4 87 19L71 17L84 41Z"/>
  <path fill="#efac43" d="M24 37Q52 26 81 34L84 42L21 44Z"/>
  <path fill="url(#cloak)" d="M13 48Q9 40 37 37Q87 31 96 45Q99 51 83 52Q57 43 27 52Q16 55 13 48Z"/>
  <use href="#star" x="55" y="21"/><use href="#star" x="41" y="29"/><use href="#star" x="68" y="26"/>
  <circle cx="87" cy="19" r="4" fill="#ffd674"/>
  <g className="hand"><path fill="#ffbb8e" d="M15 96Q8 91 13 84Q18 81 19 86Q24 83 25 91Q25 98 15 96Z"/></g>
  <g className="staff">
   <path fill="#ab6233" d="M98 114L102 54L108 54L103 115Q100 119 98 114Z"/>
   <path fill="#ffcd62" d="M105 63Q91 56 95 42Q105 52 117 42Q119 55 105 63Z"/>
   <path className="jewel" fill="url(#gem)" d="M106 26L116 40L105 54L96 40Z"/>
   <path fill="#ffc398" d="M94 90Q91 81 98 80Q103 76 105 81Q113 90 102 94Z"/>
  </g>
 </g>
 <g className="twinkle"><use href="#star" x="16" y="25"/><use href="#star" x="113" y="74"/></g>
 <g className="orbit" opacity="0"><use href="#star" x="19" y="17"/><use href="#star" x="98" y="14"/></g>
 <path className="magic" opacity="0" d="M93 30C128 11 130 42 95 58C72 69 116 77 122 54" fill="none" stroke="#78ffff" strokeWidth="3"/>
 </svg>
}
