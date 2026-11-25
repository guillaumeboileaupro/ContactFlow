import { Component } from '@angular/core';
import { bootstrapApplication } from '@angular/platform-browser';

@Component({
  selector: 'contactflow-root',
  template: `
    <main>
      <h1>ContactFlow</h1>
      <p>Gestion locale des contacts</p>
    </main>
  `,
})
class ContactFlowApp {}

void bootstrapApplication(ContactFlowApp);
