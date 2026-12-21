#!/usr/bin/env node
"use strict";

const boxen = require("boxen");
const chalk = require("chalk");
const inquirer = require("inquirer");
const clear = require("clear");
const open = require("open");

clear();

const prompt = inquirer.createPromptModule();

const questions = [
  {
    type: "list",
    name: "action",
    message: "What do you want to do?",
    choices: [
      {
        name: `Open my ${chalk.green.bold("GitHub")}`,
        value: () => {
          open("https://github.com/vyszraelhanna");
          console.log("\n" + chalk.green("→ github.com/vyszraelhanna") + "\n");
        },
      },
      {
        name: `Open my ${chalk.cyan.bold("Twitter / X")}`,
        value: () => {
          open("https://twitter.com/annavyszrael");
          console.log("\n" + chalk.cyan("→ twitter.com/annavyszrael") + "\n");
        },
      },
      {
        name: "Just quit.",
        value: () => {
          console.log(chalk.gray("\nStay curious. Hack the planet. 👋\n"));
        },
      },
    ],
  },
];

const data = {
  name: chalk.bold.green("        Vyszrael Hanna"),
  handle: chalk.white("@vyszraelhanna"),
  work: `${chalk.white("Learning Cybersecurity · White Hat")}`,
  focus: `${chalk.white("Reverse Engineering · CTF · Linux")}`,
  stack: `${chalk.white("C · Assembly · Python · Bash")}`,
  location: `${chalk.white("Budapest, Hungary")}`,
  languages: `${chalk.white("PT · EN · RU · DE · HU")}`,
  github: chalk.gray("https://github.com/") + chalk.green("vyszraelhanna"),
  twitter: chalk.gray("https://twitter.com/") + chalk.cyan("annavyszrael"),
  npx: chalk.red("npx") + " " + chalk.white("vyszraelhanna"),

  labelWork: chalk.white.bold("       Focus:"),
  labelStack: chalk.white.bold("       Stack:"),
  labelLoc: chalk.white.bold("   Location:"),
  labelLang: chalk.white.bold("  Languages:"),
  labelGitHub: chalk.white.bold("     GitHub:"),
  labelTwitter: chalk.white.bold("    Twitter:"),
  labelCard: chalk.white.bold("       Card:"),
};

const me = boxen(
  [
    `${data.name} / ${data.handle}`,
    ``,
    `${data.labelWork}  ${data.work}`,
    `${data.labelStack}  ${data.stack}`,
    `${data.labelLoc}  ${data.location}`,
    `${data.labelLang}  ${data.languages}`,
    ``,
    `${data.labelGitHub}  ${data.github}`,
    `${data.labelTwitter}  ${data.twitter}`,
    ``,
    `${data.labelCard}  ${data.npx}`,
    ``,
    `${chalk.italic("Learning to break things so I can make them safer.")}`,
    `${chalk.italic("Reverse engineering · CTF · Linux · White Hat.")}`,
  ].join("\n"),
  {
    margin: 1,
    float: "center",
    padding: 1,
    borderStyle: "double",
    borderColor: "green",
  }
);

console.log(me);

const tip = [
  `Tip: ${chalk.cyanBright.bold("cmd/ctrl + click")} on the links above`,
  `Run again anytime: ${chalk.red("npx")} ${chalk.white("vyszraelhanna")}`,
  "",
].join("\n");
console.log(tip);

prompt(questions).then((answer) => answer.action());
