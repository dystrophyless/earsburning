const group = document.querySelector(".choices");
const buttons = [...group.querySelectorAll("button")];
const panels = buttons.map(button => document.getElementById(button.getAttribute("aria-controls")));

function showOutcome(selected) {
  buttons.forEach((button, index) => {
    button.setAttribute("aria-pressed", String(button === selected));
    panels[index].hidden = button !== selected;
  });
}

if (buttons.length === 2 && panels.every(Boolean) && new Set(panels).size === 2) {
  for (const button of buttons) {
    button.addEventListener("click", () => showOutcome(button));
  }
  showOutcome(buttons[0]);
  group.hidden = false;
}
