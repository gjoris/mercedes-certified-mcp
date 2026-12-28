Feature: Inspect one car
  As a buyer comparing cars
  I want the equipment, warranty and dealer of a car
  So that I can decide whether it is worth a test drive

  Scenario: Details of the EQB in Sint-Niklaas
    Given the Certified site has the detail page of car 22211445
    When I ask for car "22211445"
    Then the price is 33990 euro
    And the warranty is 24 months
    And the car has no heat pump, no tow hitch and no 360 degree camera
    And the car is not reserved

  Scenario: A car that has been sold
    Given car 99999999 is no longer on the site
    When I ask for car "99999999"
    Then I am told the car is probably sold or withdrawn

  Scenario: Dealers near Berlaar
    When I list the dealers within 10 km of postcode "2590"
    Then I get the dealers "Hedin Automotive Lier" and "TAC nv (Truck en Auto Center)"
