Feature: Find Mercedes-Benz Certified cars near me
  As someone looking for a used electric Mercedes in Belgium
  I want to search the Certified stock around my postcode
  So that I only see cars at dealers I can reach

  Background:
    Given the Certified site lists an EQB 250 Business Line for 33990 euro at "Hedin Certified (Sint-Niklaas)"

  Scenario: Electric cars within 50 km of Berlaar
    When I search for "elektrisch" cars within 50 km of postcode "2590"
    Then I get 1 car
    And the first car is the "EQB 250 Business Line" for 33990 euro
    And its dealer is "Hedin Automotive Sint-Niklaas" at about 36 km

  Scenario: A smaller radius leaves the dealer out
    When I search for "elektrisch" cars within 20 km of postcode "2590"
    Then I get 0 cars

  Scenario: A dealer label the server does not know
    Given the dealer label on the card is "Nieuwe Partner (Ergens)"
    When I search for "elektrisch" cars within 50 km of postcode "2590"
    Then I get 1 car
    And its dealer is "Hedin Automotive Sint-Niklaas" at about 36 km

  Scenario: Filtering on a model the site knows
    When I search for model "eqb"
    Then the site is asked for model "EQB"
    And I get 1 car
