import { Component } from '@angular/core';
import { bootstrapApplication } from '@angular/platform-browser';

@Component({
  selector: 'contactflow-root',
  template: `
    <main>
      <h1><img src="assets/logo.svg" alt="ContactFlow" width="300" style="max-width: 100%; height: auto;"></h1>
      <p>Gestion locale des contacts</p>
    </main>
  `,
})
class ContactFlowApp {}

void bootstrapApplication(ContactFlowApp);
